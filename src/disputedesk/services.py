"""Business rules of DisputeDesk. All decisions use dispute_core; nothing here trusts the agent.

Every mutation writes an audit event in the same transaction as the change.
"""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from enum import Enum

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dispute_core.audit import GENESIS, AuditEvent, AuditLog, compute_hashes
from dispute_core.config import Config
from dispute_core.money import format_gbp
from dispute_core.proposal import Proposal as ProposalModel
from dispute_core.proposal import proposal_hash
from dispute_core.states import Actor, Status, TransitionError, check_transition
from dispute_core.tiers import Action, Tier, determine_tier

from .auth import Principal
from .db import AuditEntry, Case, Evidence, Note, Proposal
from .errors import ApiError, conflict, invalid, not_found, wrong_stage

WARNING_DAYS, BREACH_DAYS = 42, 56  # week 6 warning, 8-week milestone (LLD section 14)
SYSTEM = Principal("disputedesk", "system", "system")


class Queue(str, Enum):
    VULNERABLE = "Vulnerable Customers"
    SPECIALISTS = "Complaints Specialists"
    TEAM_LEADER = "Team Leader Approvals"
    MANAGER = "Manager Approvals"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _actor(p: Principal) -> tuple[str, str]:
    return {"agent": "agent", "person": "human"}.get(p.kind, "system"), p.id


def audit(s: Session, case_ref: str, who: Principal, event_type: str, payload: dict) -> None:
    prev = s.scalar(select(AuditEntry.chain_hash).where(AuditEntry.case_id == case_ref)
                    .order_by(AuditEntry.seq.desc()).limit(1)) or GENESIS
    atype, aid = _actor(who)
    eid, ts = str(uuid.uuid4()), now_iso()
    ph, ch = compute_hashes(prev, eid, ts, case_ref, atype, aid, event_type, payload)
    s.add(AuditEntry(event_id=eid, ts=ts, case_id=case_ref, actor_type=atype, actor_id=aid,
                     event_type=event_type, payload=payload, payload_hash=ph, prev_hash=prev, chain_hash=ch))
    s.flush()


def verify_audit(s: Session, case_ref: str | None = None) -> list[str]:
    q = select(AuditEntry).order_by(AuditEntry.seq)
    if case_ref:
        q = q.where(AuditEntry.case_id == case_ref)
    events = [AuditEvent(e.event_id, e.ts, e.case_id, e.actor_type, e.actor_id, e.event_type, e.payload,
                         e.payload_hash, e.prev_hash, e.chain_hash) for e in s.scalars(q)]
    return AuditLog.from_events(events).verify(case_ref)


def get_case(s: Session, case_id: int) -> Case:
    c = s.get(Case, case_id)
    if c is None:
        raise not_found("Case")
    return c


def get_proposal(s: Session, proposal_id: str) -> Proposal:
    p = s.get(Proposal, proposal_id)
    if p is None:
        raise not_found("Proposal")
    return p


def move(s: Session, case: Case, to: Status, actor: Actor, who: Principal, **guards) -> None:
    frm = Status(case.status)
    try:
        check_transition(frm, to, actor, **guards)
    except TransitionError as exc:
        raise wrong_stage(str(exc)) from exc
    case.status = to.value
    audit(s, case.ref, who, "state_change", {"from": frm.value, "to": to.value})


# ---------------------------------------------------------------- complaint clock

def clock(case: Case, today: date) -> dict:
    days = (today - case.complaint_start_date).days
    open_ = case.status != Status.RESOLVED.value
    return {"days_elapsed": days, "warning": open_ and days >= WARNING_DAYS, "breached": open_ and days >= BREACH_DAYS,
            "warning_date": (case.complaint_start_date + timedelta(days=WARNING_DAYS)).isoformat(),
            "due_date": (case.complaint_start_date + timedelta(days=BREACH_DAYS)).isoformat()}


# ---------------------------------------------------------------- agent connector actions

def create_case(s: Session, who: Principal, d, today: date) -> tuple[Case, bool]:
    if d.source_message_id:
        existing = s.scalar(select(Case).where(Case.source_message_id == d.source_message_id))
        if existing:
            return existing, False  # idempotent on source message id
    c = Case(source_message_id=d.source_message_id, customer_ref=d.customer_ref, customer_name=d.customer_name,
             dispute_type=d.dispute_type, channel=d.channel, disputed_amount_pence=d.disputed_amount_pence,
             period_start=d.period_start, period_end=d.period_end,
             complaint_start_date=d.complaint_start_date or today,
             vulnerability_flag=d.vulnerability_flag, status=Status.NEW.value, created_at=now_iso())
    s.add(c)
    s.flush()
    audit(s, c.ref, who, "state_change", {"from": None, "to": "New", "channel": d.channel})
    s.commit()
    return c, True


AGENT_STATUS_TARGETS = {Status.VERIFIED, Status.EVIDENCE_GATHERED, Status.RESOLVED}


def update_status(s: Session, who: Principal, case_id: int, to: Status) -> Case:
    c = get_case(s, case_id)
    if to is Status.HANDED_OFF:
        raise invalid("Use route_to_queue to hand off, so a queue and summary are recorded")
    if to not in AGENT_STATUS_TARGETS:
        raise ApiError(403, "NOT_PERMITTED", f"The agent cannot set status {to.value}; it happens through proposals and people")
    if c.vulnerability_flag:
        raise ApiError(403, "NOT_PERMITTED", "Vulnerability flag is set: the agent may only hand the case off")
    move(s, c, to, Actor.SYSTEM, who)
    s.commit()
    return c


def add_note(s: Session, who: Principal, case_id: int, text: str) -> Note:
    c = get_case(s, case_id)
    n = Note(case_id=c.id, author_kind="agent" if who.kind == "agent" else "person", author=who.id, text=text, ts=now_iso())
    s.add(n)
    s.flush()
    audit(s, c.ref, who, "message_out", {"note_id": n.id, "chars": len(text)})
    s.commit()
    return n


def route_to_queue(s: Session, who: Principal, case_id: int, queue: Queue, summary: str, reason: str) -> Case:
    c = get_case(s, case_id)
    actor = Actor.SYSTEM if who.kind == "agent" else Actor.PERSON
    if c.status != Status.HANDED_OFF.value:
        move(s, c, Status.HANDED_OFF, actor, who, has_handoff_reason=bool(reason.strip()))
    c.queue, c.handoff_reason, c.handoff_summary = queue.value, reason, summary
    s.add(Note(case_id=c.id, author_kind="agent" if who.kind == "agent" else "person", author=who.id,
               text=f"Handed to {queue.value}: {reason}. {summary}", ts=now_iso()))
    audit(s, c.ref, who, "handoff", {"queue": queue.value, "reason": reason})
    s.commit()
    return c


def case_history(s: Session, case: Case, exclude: str | None = None) -> dict[Action, int]:
    totals: dict[Action, int] = defaultdict(int)
    for p in case.proposals:
        if p.status == "Approved" and p.id != exclude:
            totals[Action(p.action_type)] += p.amount_pence
    return totals


def _queue_for(tier: int) -> Queue:
    return Queue.MANAGER if tier >= 3 else Queue.TEAM_LEADER


def submit_proposal(s: Session, cfg: Config, who: Principal, case_id: int, data) -> tuple[Proposal, bool]:
    c = get_case(s, case_id)
    p: ProposalModel = data.proposal
    h = proposal_hash(p)
    existing = s.get(Proposal, p.proposal_id)
    if existing:
        if existing.proposal_hash == h and existing.case_id == c.id:
            return existing, False  # same submission again: idempotent
        raise conflict("A different proposal already uses this proposal_id")
    if c.vulnerability_flag:
        raise ApiError(403, "NOT_PERMITTED", "Vulnerability flag is set: the agent may not propose")
    if p.case_id != c.ref:
        raise invalid(f"proposal.case_id must be {c.ref}")
    if p.action_type is Action.FINAL_RESPONSE:
        raise invalid("A final response is sent by a person; it is not a proposal action")
    if p.version != 1:
        raise invalid("A first proposal must be version 1; people create later versions by editing")
    if c.status != Status.EVIDENCE_GATHERED.value:
        raise wrong_stage(f"Proposals are accepted at stage Evidence Gathered, not {c.status}")
    if data.verifier_result != "Pass":
        raise invalid("A proposal that failed the verifier must be handed off, not submitted")

    tier = determine_tier(action=p.action_type, amount_pence=p.amount_pence, direction=p.direction,
                          has_exception=data.has_exception, reversible=data.reversible,
                          case_history=case_history(s, c), cfg=cfg)
    auto = tier is Tier.ONE and cfg.auto_action_enabled and c.dispute_type in cfg.auto_action_dispute_types
    row = Proposal(id=p.proposal_id, case_id=c.id, version=p.version, status="Submitted", action_type=p.action_type.value,
                   amount_pence=p.amount_pence, body=p.model_dump(mode="json"), proposal_hash=h, tier=int(tier),
                   auto_eligible=auto, verifier_result="Pass", has_exception=data.has_exception,
                   reversible=data.reversible, created_at=now_iso())
    s.add(row)
    for e in data.evidence:
        s.add(Evidence(case_id=c.id, evidence_type=e.evidence_type, source_system=e.source_system,
                       period=e.period, reference=e.reference, summary=e.summary))
    s.flush()
    s.refresh(c)
    audit(s, c.ref, who, "proposal_created", {"proposal_id": row.id, "hash": h, "action": row.action_type,
                                              "amount_pence": row.amount_pence, "tier": int(tier), "calc_ref": p.calc_ref})
    audit(s, c.ref, who, "verifier_result", {"proposal_id": row.id, "result": "Pass"})
    move(s, c, Status.PROPOSED, Actor.SYSTEM, SYSTEM)
    if auto:
        move(s, c, Status.APPROVED, Actor.SYSTEM_AUTO, SYSTEM, tier=Tier.ONE)
        row.status, row.approval_mode, row.approved_by, row.approved_hash = "Approved", "auto", "system", h
        row.decided_at = now_iso()
        audit(s, c.ref, SYSTEM, "approval_decision", {"proposal_id": row.id, "mode": "auto", "hash": h})
    else:
        move(s, c, Status.AWAITING_APPROVAL, Actor.SYSTEM, SYSTEM, tier=Tier.TWO if tier is Tier.ONE else tier)
        c.queue = _queue_for(int(tier)).value
        audit(s, c.ref, SYSTEM, "approval_submitted", {"proposal_id": row.id, "tier": int(tier), "queue": c.queue})
    s.commit()
    return row, True


def approval_status(s: Session, proposal_id: str) -> dict:
    p = get_proposal(s, proposal_id)
    current = proposal_hash(ProposalModel(**p.body))
    return {"proposal_id": p.id, "status": p.status, "tier": p.tier, "approval_mode": p.approval_mode,
            "approved_by": p.approved_by, "approved_hash": p.approved_hash, "current_hash": current,
            "approval_valid": p.status == "Approved" and p.approved_hash == current}


# ---------------------------------------------------------------- people

def approve(s: Session, who: Principal, proposal_id: str, presented_hash: str) -> Proposal:
    p = get_proposal(s, proposal_id)
    c = p.case
    if p.status != "Submitted" or c.status != Status.AWAITING_APPROVAL.value:
        raise wrong_stage("This proposal is not waiting for approval")
    if who.max_tier < p.tier:
        needed = "a manager" if p.tier >= 3 else "a team leader"
        raise ApiError(403, "NOT_PERMITTED", f"Tier {p.tier} needs {needed}")
    recomputed = proposal_hash(ProposalModel(**p.body))
    if recomputed != p.proposal_hash:
        raise conflict("Stored proposal no longer matches its hash; approval refused and the case needs review")
    if presented_hash != p.proposal_hash:
        raise conflict("The proposal changed since you opened it; reload and review the current version")
    move(s, c, Status.APPROVED, Actor.PERSON, who, approval_hash_matches=True)
    p.status, p.approval_mode, p.approved_by, p.approved_hash, p.decided_at = "Approved", "person", who.id, recomputed, now_iso()
    audit(s, c.ref, who, "approval_decision", {"proposal_id": p.id, "decision": "approved", "hash": recomputed, "tier": p.tier})
    s.commit()
    return p


def reject(s: Session, who: Principal, proposal_id: str, reason: str) -> Proposal:
    p = get_proposal(s, proposal_id)
    c = p.case
    if p.status != "Submitted" or c.status != Status.AWAITING_APPROVAL.value:
        raise wrong_stage("This proposal is not waiting for approval")
    p.status, p.decision_reason, p.decided_at = "Rejected", reason, now_iso()
    move(s, c, Status.HANDED_OFF, Actor.PERSON, who, has_handoff_reason=True)
    c.queue, c.handoff_reason, c.handoff_summary = Queue.SPECIALISTS.value, f"Proposal not approved: {reason}", reason
    s.add(Note(case_id=c.id, author_kind="person", author=who.id, text=f"Did not approve the proposal. Reason: {reason}", ts=now_iso()))
    audit(s, c.ref, who, "approval_decision", {"proposal_id": p.id, "decision": "rejected", "reason": reason})
    s.commit()
    return p


def edit_proposal(s: Session, cfg: Config, who: Principal, proposal_id: str, amount_pence: int,
                  calc_ref: str | None, reason: str) -> Proposal:
    old = get_proposal(s, proposal_id)
    c = old.case
    if old.status != "Submitted" or c.status != Status.AWAITING_APPROVAL.value:
        raise wrong_stage("Only a proposal waiting for approval can be edited")
    if who.max_tier < old.tier:
        raise ApiError(403, "NOT_PERMITTED", f"Editing a tier {old.tier} proposal needs a higher role")
    body = dict(old.body)
    base = old.id.split("-v")[0]
    body.update(amount_pence=amount_pence, version=old.version + 1, proposal_id=f"{base}-v{old.version + 1}")
    if calc_ref:
        body["calc_ref"] = calc_ref
    msg = dict(body["customer_message"])
    params = dict(msg["params"])
    if "amount_gbp" in params:
        params["amount_gbp"] = format_gbp(amount_pence)  # the message must always equal the figure
    body["customer_message"] = {**msg, "params": params}
    try:
        new = ProposalModel(**body)
    except ValueError as exc:
        raise invalid(str(exc)) from exc
    h = proposal_hash(new)
    tier = determine_tier(action=new.action_type, amount_pence=new.amount_pence, direction=new.direction,
                          has_exception=old.has_exception, reversible=old.reversible,
                          case_history=case_history(s, c, exclude=old.id), cfg=cfg)
    old.status, old.decision_reason, old.decided_at = "Superseded", f"Edited by {who.id}: {reason}", now_iso()
    row = Proposal(id=new.proposal_id, case_id=c.id, version=new.version, status="Submitted", action_type=new.action_type.value,
                   amount_pence=new.amount_pence, body=new.model_dump(mode="json"), proposal_hash=h, tier=int(tier),
                   auto_eligible=False, verifier_result="Person-edited", has_exception=old.has_exception,
                   reversible=old.reversible, edited_by=who.id, created_at=now_iso())
    s.add(row)
    s.flush()
    s.refresh(c)
    audit(s, c.ref, who, "proposal_created", {"proposal_id": row.id, "supersedes": old.id, "hash": h,
                                              "amount_pence": row.amount_pence, "tier": int(tier), "reason": reason})
    move(s, c, Status.PROPOSED, Actor.PERSON, who)
    move(s, c, Status.AWAITING_APPROVAL, Actor.SYSTEM, SYSTEM, tier=Tier.TWO if tier is Tier.ONE else tier)
    c.queue = _queue_for(int(tier)).value
    audit(s, c.ref, SYSTEM, "approval_submitted", {"proposal_id": row.id, "tier": int(tier), "queue": c.queue})
    s.commit()
    return row


def final_response(s: Session, who: Principal, case_id: int) -> Case:
    c = get_case(s, case_id)
    approved = [p for p in c.proposals if p.status == "Approved"]
    if c.status != Status.APPROVED.value or not approved:
        raise wrong_stage("A final response needs an approved proposal")
    move(s, c, Status.CUSTOMER_NOTIFIED, Actor.PERSON, who)
    c.signed_off_by, c.signed_off_at = who.id, now_iso()
    s.add(Note(case_id=c.id, author_kind="person", author=who.id, text="Reviewed the draft and sent the final response.", ts=now_iso()))
    audit(s, c.ref, who, "message_out", {"final_response": True, "signed_off_by": who.id})
    s.commit()
    return c


def resolve(s: Session, who: Principal, case_id: int) -> Case:
    c = get_case(s, case_id)
    move(s, c, Status.RESOLVED, Actor.PERSON, who)
    s.commit()
    return c


def take(s: Session, who: Principal, case_id: int) -> Case:
    c = get_case(s, case_id)
    if c.status != Status.HANDED_OFF.value:
        raise wrong_stage("Only a handed-off case can be taken")
    c.owner = who.id
    s.add(Note(case_id=c.id, author_kind="person", author=who.id, text="Took ownership of the case.", ts=now_iso()))
    audit(s, c.ref, who, "handoff", {"taken_by": who.id})
    s.commit()
    return c


def list_cases(s: Session, status: str | None, queue: str | None) -> list[Case]:
    q = select(Case).order_by(Case.id.desc())
    if status:
        q = q.where(Case.status == status)
    if queue:
        q = q.where(Case.queue == queue)
    return list(s.scalars(q))


def queue_counts(s: Session) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {q.value: {"Handed Off": 0, "Awaiting Approval": 0} for q in Queue}
    rows = s.execute(select(Case.queue, Case.status, func.count()).where(
        Case.queue.is_not(None), Case.status.in_(["Handed Off", "Awaiting Approval"])).group_by(Case.queue, Case.status))
    for q, st, n in rows:
        out.setdefault(q, {"Handed Off": 0, "Awaiting Approval": 0})[st] = n
    return out
