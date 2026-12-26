"""HTTP routes. /api/agent/* is the CRM connector surface (the seven actions); the rest is for people."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from . import services as svc
from .auth import Principal, agent_only, person_only, principal
from .schemas import (ApproveIn, CaseCreate, EditIn, NoteIn, ProposalSubmit, ReasonIn, RouteIn, StatusUpdate)
from .views import case_view, proposal_view


def get_session(request: Request):
    session = request.app.state.sessionmaker()
    try:
        yield session
    finally:
        session.close()


def today(request: Request) -> date:
    return request.app.state.today()


agent = APIRouter(prefix="/api/agent", tags=["connector (agent)"])
people = APIRouter(prefix="/api", tags=["people"])


# ---- the seven connector actions -------------------------------------------------

@agent.post("/cases", status_code=201)
def create_case(body: CaseCreate, response: Response, who: Principal = Depends(agent_only),
                s: Session = Depends(get_session), d: date = Depends(today)):
    c, created = svc.create_case(s, who, body, d)
    response.status_code = 201 if created else 200
    return case_view(c, d)


@agent.get("/cases/{case_id}")
def get_case(case_id: int, who: Principal = Depends(agent_only), s: Session = Depends(get_session), d: date = Depends(today)):
    return case_view(svc.get_case(s, case_id), d)


@agent.put("/cases/{case_id}/status")
def update_status(case_id: int, body: StatusUpdate, who: Principal = Depends(agent_only),
                  s: Session = Depends(get_session), d: date = Depends(today)):
    return case_view(svc.update_status(s, who, case_id, body.status), d, detail=False)


@agent.post("/cases/{case_id}/notes", status_code=201)
def add_note(case_id: int, body: NoteIn, who: Principal = Depends(agent_only), s: Session = Depends(get_session)):
    n = svc.add_note(s, who, case_id, body.text)
    return {"id": n.id, "ts": n.ts}


@agent.post("/cases/{case_id}/proposals")
def submit_proposal(request: Request, case_id: int, body: ProposalSubmit, response: Response,
                    who: Principal = Depends(agent_only), s: Session = Depends(get_session)):
    p, created = svc.submit_proposal(s, request.app.state.cfg, who, case_id, body)
    response.status_code = 201 if created else 200
    return proposal_view(p)


@agent.get("/proposals/{proposal_id}/approval")
def get_approval_status(proposal_id: str, who: Principal = Depends(agent_only), s: Session = Depends(get_session)):
    return svc.approval_status(s, proposal_id)


@agent.post("/cases/{case_id}/route")
def route_to_queue(case_id: int, body: RouteIn, who: Principal = Depends(agent_only),
                   s: Session = Depends(get_session), d: date = Depends(today)):
    return case_view(svc.route_to_queue(s, who, case_id, body.queue, body.summary, body.reason), d, detail=False)


# ---- people --------------------------------------------------------------------

@people.get("/cases")
def list_cases(status: str | None = None, queue: str | None = None, who: Principal = Depends(person_only),
               s: Session = Depends(get_session), d: date = Depends(today)):
    return [case_view(c, d, detail=False) for c in svc.list_cases(s, status, queue)]


@people.get("/cases/{case_id}")
def case_detail(case_id: int, who: Principal = Depends(person_only), s: Session = Depends(get_session), d: date = Depends(today)):
    return case_view(svc.get_case(s, case_id), d)


@people.post("/proposals/{proposal_id}/approve")
def approve(proposal_id: str, body: ApproveIn, who: Principal = Depends(person_only), s: Session = Depends(get_session)):
    return proposal_view(svc.approve(s, who, proposal_id, body.proposal_hash))


@people.post("/proposals/{proposal_id}/reject")
def reject(proposal_id: str, body: ReasonIn, who: Principal = Depends(person_only), s: Session = Depends(get_session)):
    return proposal_view(svc.reject(s, who, proposal_id, body.reason))


@people.post("/proposals/{proposal_id}/edit", status_code=201)
def edit(request: Request, proposal_id: str, body: EditIn, who: Principal = Depends(person_only), s: Session = Depends(get_session)):
    return proposal_view(svc.edit_proposal(s, request.app.state.cfg, who, proposal_id, body.amount_pence, body.calc_ref, body.reason))


@people.post("/cases/{case_id}/final-response")
def final_response(case_id: int, who: Principal = Depends(person_only), s: Session = Depends(get_session), d: date = Depends(today)):
    return case_view(svc.final_response(s, who, case_id), d, detail=False)


@people.post("/cases/{case_id}/resolve")
def resolve(case_id: int, who: Principal = Depends(person_only), s: Session = Depends(get_session), d: date = Depends(today)):
    return case_view(svc.resolve(s, who, case_id), d, detail=False)


@people.post("/cases/{case_id}/take")
def take(case_id: int, who: Principal = Depends(person_only), s: Session = Depends(get_session), d: date = Depends(today)):
    return case_view(svc.take(s, who, case_id), d, detail=False)


@people.post("/cases/{case_id}/hand-off")
def hand_off(case_id: int, body: RouteIn, who: Principal = Depends(person_only), s: Session = Depends(get_session), d: date = Depends(today)):
    return case_view(svc.route_to_queue(s, who, case_id, body.queue, body.summary, body.reason), d, detail=False)


@people.get("/queues")
def queues(who: Principal = Depends(person_only), s: Session = Depends(get_session)):
    return svc.queue_counts(s)


@people.get("/alerts/complaint-clock")
def clock_alerts(who: Principal = Depends(person_only), s: Session = Depends(get_session), d: date = Depends(today)):
    views = [case_view(c, d, detail=False) for c in svc.list_cases(s, None, None)]
    return [v for v in views if v["complaint_clock"]["warning"] or v["complaint_clock"]["breached"]]


@people.get("/audit/{case_id}")
def audit_trail(case_id: int, who: Principal = Depends(person_only), s: Session = Depends(get_session)):
    from sqlalchemy import select

    from .db import AuditEntry
    ref = svc.get_case(s, case_id).ref
    rows = s.scalars(select(AuditEntry).where(AuditEntry.case_id == ref).order_by(AuditEntry.seq))
    return {"case": ref, "problems": svc.verify_audit(s, ref),
            "events": [{"ts": e.ts, "actor": f"{e.actor_type}:{e.actor_id}", "event_type": e.event_type,
                        "payload": e.payload, "chain_hash": e.chain_hash} for e in rows]}


@people.get("/audit-verify")
def audit_verify(who: Principal = Depends(person_only), s: Session = Depends(get_session)):
    return {"problems": svc.verify_audit(s)}


health = APIRouter()


@health.get("/health")
def health_check():
    return {"status": "ok"}
