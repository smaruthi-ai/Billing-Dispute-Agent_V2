"""Hash-chained, append-only audit log, one chain per case (LLD section 5.3).

Deviation from the LLD text, to be reflected there: the LLD defines
chain_hash = sha256(prev_hash || payload_hash), which leaves the timestamp, actor and event
type outside the chain. Here a meta_hash over those fields is chained as well, so changing
any field of an event breaks verification.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from .hashing import canonical_json, sha256_hex

GENESIS = "0" * 64
EVENT_TYPES = frozenset({
    "message_in", "message_out", "tool_call", "tool_result", "guardrail_decision",
    "policy_citation", "calculation", "proposal_created", "verifier_result",
    "approval_submitted", "approval_decision", "handoff", "state_change",
    "config_change", "kill_switch",
})
ACTOR_TYPES = frozenset({"agent", "human", "system"})


@dataclass(frozen=True)
class AuditEvent:
    event_id: str
    ts: str
    case_id: str
    actor_type: str
    actor_id: str
    event_type: str
    payload: dict
    payload_hash: str
    prev_hash: str
    chain_hash: str


def compute_hashes(prev_hash: str, event_id: str, ts: str, case_id: str, actor_type: str,
            actor_id: str, event_type: str, payload: dict) -> tuple[str, str]:
    payload_hash = sha256_hex(canonical_json(payload))
    meta_hash = sha256_hex(canonical_json({
        "event_id": event_id, "ts": ts, "case_id": case_id,
        "actor_type": actor_type, "actor_id": actor_id, "event_type": event_type,
    }))
    return payload_hash, sha256_hex(prev_hash + payload_hash + meta_hash)


class AuditLog:
    """In-memory model of the insert-only audit table. The real store grants INSERT only."""

    def __init__(self) -> None:
        self._events: list[AuditEvent] = []

    @classmethod
    def from_events(cls, events: list[AuditEvent]) -> "AuditLog":
        """Wrap events loaded from storage so verify() can check them."""
        log = cls()
        log._events = list(events)
        return log

    def append(self, case_id: str, actor_type: str, actor_id: str, event_type: str,
               payload: dict, *, ts: str | None = None, event_id: str | None = None) -> AuditEvent:
        if actor_type not in ACTOR_TYPES:
            raise ValueError(f"unknown actor_type {actor_type!r}")
        if event_type not in EVENT_TYPES:
            raise ValueError(f"unknown event_type {event_type!r}")
        prev = self.last_hash(case_id)
        eid = event_id or str(uuid.uuid4())
        when = ts or datetime.now(timezone.utc).isoformat()
        payload_hash, chain_hash = compute_hashes(prev, eid, when, case_id, actor_type, actor_id, event_type, payload)
        ev = AuditEvent(eid, when, case_id, actor_type, actor_id, event_type, payload, payload_hash, prev, chain_hash)
        self._events.append(ev)
        return ev

    def last_hash(self, case_id: str) -> str:
        for ev in reversed(self._events):
            if ev.case_id == case_id:
                return ev.chain_hash
        return GENESIS

    def events(self, case_id: str | None = None) -> list[AuditEvent]:
        return [e for e in self._events if case_id is None or e.case_id == case_id]

    def verify(self, case_id: str | None = None) -> list[str]:
        """Recompute every chain. Returns a list of problems; an empty list means intact."""
        problems: list[str] = []
        cases = {e.case_id for e in self._events} if case_id is None else {case_id}
        for cid in sorted(cases):
            prev = GENESIS
            for i, e in enumerate(self.events(cid)):
                if e.prev_hash != prev:
                    problems.append(f"{cid}[{i}]: prev_hash does not match the previous event")
                payload_hash, chain_hash = compute_hashes(
                    e.prev_hash, e.event_id, e.ts, e.case_id, e.actor_type, e.actor_id, e.event_type, e.payload)
                if payload_hash != e.payload_hash:
                    problems.append(f"{cid}[{i}]: payload was changed")
                if chain_hash != e.chain_hash:
                    problems.append(f"{cid}[{i}]: event was changed")
                prev = e.chain_hash
        return problems
