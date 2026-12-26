"""Case state machine (LLD section 4). Enforced here and again by the DisputeDesk API."""
from __future__ import annotations

from enum import Enum

from .tiers import Tier


class Status(str, Enum):
    NEW = "New"
    VERIFIED = "Verified"
    EVIDENCE_GATHERED = "Evidence Gathered"
    PROPOSED = "Proposed"
    AWAITING_APPROVAL = "Awaiting Approval"
    APPROVED = "Approved"
    CUSTOMER_NOTIFIED = "Customer Notified"
    RESOLVED = "Resolved"
    HANDED_OFF = "Handed Off"


class Actor(str, Enum):
    SYSTEM = "system"
    SYSTEM_AUTO = "system_auto"  # tier-1 automatic action
    PERSON = "person"


class TransitionError(Exception):
    pass


S, A, P = Actor.SYSTEM, Actor.SYSTEM_AUTO, Actor.PERSON
ALLOWED: dict[tuple[Status, Status], set[Actor]] = {
    (Status.NEW, Status.VERIFIED): {S},
    (Status.VERIFIED, Status.EVIDENCE_GATHERED): {S},
    (Status.EVIDENCE_GATHERED, Status.PROPOSED): {S},
    (Status.PROPOSED, Status.AWAITING_APPROVAL): {S},
    (Status.PROPOSED, Status.APPROVED): {A},
    (Status.AWAITING_APPROVAL, Status.APPROVED): {P},
    (Status.AWAITING_APPROVAL, Status.PROPOSED): {P},  # reviewer edit: new proposal
    (Status.APPROVED, Status.CUSTOMER_NOTIFIED): {P},  # a person signs off the final response
    (Status.CUSTOMER_NOTIFIED, Status.RESOLVED): {S, P},
}
# Hand-off is allowed from any open state, by the system (guardrail, kill switch, failed check)
# or by a person (take over, customer asks for a person).
for _frm in Status:
    if _frm not in (Status.RESOLVED, Status.HANDED_OFF):
        ALLOWED[(_frm, Status.HANDED_OFF)] = {S, P}


def check_transition(
    frm: Status,
    to: Status,
    actor: Actor,
    *,
    tier: Tier | None = None,
    approval_hash_matches: bool | None = None,
    has_handoff_reason: bool = True,
) -> None:
    """Raise TransitionError unless the move is allowed. Returns None when it is."""
    allowed = ALLOWED.get((frm, to))
    if allowed is None:
        raise TransitionError(f"{frm.value} -> {to.value} is not a valid transition")
    if actor not in allowed:
        raise TransitionError(f"{actor.value} may not move {frm.value} -> {to.value}")

    if (frm, to) == (Status.PROPOSED, Status.APPROVED) and tier is not Tier.ONE:
        raise TransitionError("only a tier-1 proposal can be approved automatically")
    if (frm, to) == (Status.PROPOSED, Status.AWAITING_APPROVAL) and tier in (None, Tier.ONE):
        raise TransitionError("only a tier 2 or 3 proposal waits for approval")
    if (frm, to) == (Status.AWAITING_APPROVAL, Status.APPROVED) and approval_hash_matches is not True:
        raise TransitionError("approval hash does not match the current proposal")
    if to is Status.HANDED_OFF and not has_handoff_reason:
        raise TransitionError("Handed Off requires a reason")
