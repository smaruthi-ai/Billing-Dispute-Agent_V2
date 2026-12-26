"""JSON views of the records."""
from __future__ import annotations

from datetime import date

from .db import Case, Proposal
from .services import clock


def proposal_view(p: Proposal) -> dict:
    return {"proposal_id": p.id, "version": p.version, "status": p.status, "action_type": p.action_type,
            "amount_pence": p.amount_pence, "tier": p.tier, "auto_eligible": p.auto_eligible,
            "proposal_hash": p.proposal_hash, "verifier_result": p.verifier_result, "approval_mode": p.approval_mode,
            "approved_by": p.approved_by, "edited_by": p.edited_by, "decision_reason": p.decision_reason,
            "calc_ref": p.body.get("calc_ref"), "customer_message": p.body.get("customer_message"),
            "policy_citations": p.body.get("policy_citations"), "reasoning_summary": p.body.get("reasoning_summary", "")}


def case_view(c: Case, today: date, detail: bool = True) -> dict:
    v = {"id": c.id, "ref": c.ref, "customer_ref": c.customer_ref, "customer_name": c.customer_name,
         "dispute_type": c.dispute_type, "channel": c.channel, "disputed_amount_pence": c.disputed_amount_pence,
         "status": c.status, "vulnerability_flag": c.vulnerability_flag, "queue": c.queue, "owner": c.owner,
         "handoff_reason": c.handoff_reason, "complaint_start_date": c.complaint_start_date.isoformat(),
         "complaint_clock": clock(c, today), "signed_off_by": c.signed_off_by,
         "current_proposal": next((proposal_view(p) for p in reversed(c.proposals) if p.status != "Superseded"), None)}
    if detail:
        v.update(period_start=c.period_start.isoformat() if c.period_start else None,
                 period_end=c.period_end.isoformat() if c.period_end else None,
                 handoff_summary=c.handoff_summary,
                 proposals=[proposal_view(p) for p in c.proposals],
                 evidence=[{"evidence_type": e.evidence_type, "source_system": e.source_system, "period": e.period,
                            "reference": e.reference, "summary": e.summary} for e in c.evidence],
                 notes=[{"author_kind": n.author_kind, "author": n.author, "text": n.text, "ts": n.ts} for n in c.notes])
    return v
