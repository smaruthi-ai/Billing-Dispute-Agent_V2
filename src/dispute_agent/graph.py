"""The agent flow as a LangGraph graph (LLD section 5).

intake -> lookup -> open_case -> verify_identity -> gather_evidence -> calculate -> draft -> verify -> submit
Any node can divert to `handoff`. The agent never approves, rejects, sets a tier or sends a final response:
it submits a proposal and the DisputeDesk API decides the tier and who must approve.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Callable, TypedDict

from langgraph.graph import END, StateGraph

from dispute_core.money import format_gbp
from dispute_core.proposal import Proposal

from .calculation import CALCULATORS
from .connector import ConnectorError, CrmConnector
from .model import SUPPORTED_TYPES, ModelClient, prompt_version, vulnerability_keywords
from .policy import citations_for
from .source import AccountSource

VULNERABLE_Q, SPECIALISTS_Q = "Vulnerable Customers", "Complaints Specialists"
MIN_CONFIDENCE = 0.7
TEMPLATES = {"estimated_read": "TPL-ADJ-01", "back_billing": "TPL-BB-01"}


@dataclass
class InboundMessage:
    message_id: str
    customer_ref: str
    channel: str
    text: str


@dataclass
class Deps:
    connector: CrmConnector
    source: AccountSource
    model: ModelClient
    today: Callable[[], date] = date.today


class State(TypedDict, total=False):
    message: InboundMessage
    intake: object
    intake_error: str
    account: dict
    case: dict
    vulnerable: bool
    facts: dict
    calc: object
    evidence: list
    proposal: dict
    handoff: dict
    result: dict


def _handoff(queue: str, reason: str, summary: str = "") -> dict:
    return {"handoff": {"queue": queue, "reason": reason, "summary": summary or reason}}


def build_graph(d: Deps):
    def intake(st: State):
        try:
            return {"intake": d.model.extract_intake(st["message"].text)}
        except Exception as e:  # model outage, bad output, budget: never guess, a person takes over
            return {"intake": None, "intake_error": type(e).__name__}

    def lookup(st: State):
        return {"account": d.source.get_account(st["message"].customer_ref)}

    def open_case(st: State):
        m, it, acct = st["message"], st.get("intake"), st.get("account")
        dtype = it.dispute_type if it else "unclassified"
        vulnerable = bool((it and it.vulnerability_signals) or vulnerability_keywords(m.text) or (acct and acct.get("vulnerable")))
        facts = (acct or {}).get(dtype)
        amount, ps, pe = 0, None, None
        if facts and dtype in CALCULATORS:
            amount = CALCULATORS[dtype](facts).billed_pence
            ps, pe = facts.get("period_start"), facts.get("period_end")
        body = {"source_message_id": m.message_id, "customer_ref": m.customer_ref,
                "customer_name": (acct or {}).get("name", ""), "dispute_type": dtype, "channel": m.channel,
                "disputed_amount_pence": amount, "vulnerability_flag": vulnerable}
        if ps:
            body.update(period_start=ps, period_end=pe)
        try:
            case, created = d.connector.create_case(body)
        except ConnectorError as e:
            return {"result": {"outcome": "error", "stage": "open_case", "detail": str(e)}}
        if not created and case["status"] != "New":
            return {"case": case, "result": {"outcome": "already_processed", "case_ref": case["ref"], "status": case["status"]}}
        out = {"case": case, "vulnerable": vulnerable, "facts": facts or {}}
        if vulnerable:
            out.update(_handoff(VULNERABLE_Q, "Vulnerability indicators: a trained person must handle this case"))
        elif acct is None:
            out.update(_handoff(SPECIALISTS_Q, "Customer could not be matched to an account, so identity is not verified"))
        elif it is None:
            out.update(_handoff(SPECIALISTS_Q, "The classification model was unavailable or returned unusable output"))
        elif dtype not in SUPPORTED_TYPES or it.confidence < MIN_CONFIDENCE:
            out.update(_handoff(SPECIALISTS_Q, f"Dispute type '{dtype}' is unsupported or unclear (confidence {it.confidence:.2f})"))
        elif not facts:
            out.update(_handoff(SPECIALISTS_Q, f"No {dtype} evidence found on the account"))
        return out

    def verify_identity(st: State):
        c = st["case"]
        try:
            d.connector.update_status(c["id"], "Verified")
            d.connector.add_note(c["id"], f"Agent run: model={d.model.name}; prompts={prompt_version()}; account matched")
        except ConnectorError as e:
            return _handoff(SPECIALISTS_Q, f"CRM refused a step: {e.code}")
        return {}

    def gather_evidence(st: State):
        c, f, dtype = st["case"], st["facts"], st["case"]["dispute_type"]
        calc = CALCULATORS[dtype](f)
        evidence = [
            {"evidence_type": "bill", "source_system": "billing", "period": f"{f.get('period_start', '')} to {f.get('period_end', '')}".strip(),
             "reference": f["bill_ref"], "summary": f"Bill {f['bill_ref']} for {format_gbp(calc.billed_pence)}"},
            {"evidence_type": "calculation", "source_system": "agent-calculation", "period": "", "reference": calc.calc_ref,
             "summary": f"{calc.explanation}. Adjustment {format_gbp(calc.amount_pence)}"},
        ]
        try:
            d.connector.update_status(c["id"], "Evidence Gathered")
        except ConnectorError as e:
            return _handoff(SPECIALISTS_Q, f"CRM refused a step: {e.code}")
        return {"calc": calc, "evidence": evidence}

    def calculate(st: State):
        calc = st["calc"]
        if calc.amount_pence <= 0:
            return _handoff(SPECIALISTS_Q, "The evidence does not support an adjustment; only a person can decide to reject",
                            f"Calculated adjustment is {format_gbp(0)}. {calc.explanation}")
        return {}

    def draft(st: State):
        c, calc, it = st["case"], st["calc"], st["intake"]
        body = Proposal(
            proposal_id=f"{c['ref']}-P1", case_id=c["ref"], version=1, dispute_type=calc.dispute_type,
            action_type=calc.action, amount_pence=calc.amount_pence, direction="favours_customer", calc_ref=calc.calc_ref,
            policy_citations=citations_for(calc.dispute_type, d.today()),
            evidence_refs=sorted(e["reference"] for e in st["evidence"]),
            customer_message={"template_id": TEMPLATES[calc.dispute_type], "params": {"amount_gbp": format_gbp(calc.amount_pence)}},
            reasoning_summary=calc.explanation[:1000], confidence=it.confidence,
            created_at=datetime.now(timezone.utc).isoformat())
        return {"proposal": body.model_dump(mode="json")}

    def verify(st: State):
        calc, prop = st["calc"], st["proposal"]
        packet = {"facts": st["facts"], "calc": {"dispute_type": calc.dispute_type, "amount_pence": calc.amount_pence,
                                                  "billed_pence": calc.billed_pence, "calc_ref": calc.calc_ref},
                  "proposal": {k: prop[k] for k in ("dispute_type", "action_type", "amount_pence", "direction", "calc_ref",
                                                    "policy_citations", "customer_message")}}
        try:
            verdict = d.model.verify(packet)
        except Exception as e:
            return _handoff(SPECIALISTS_Q, f"Verifier unavailable or unusable ({type(e).__name__}); not submitted")
        if verdict.result != "Pass":
            return _handoff(SPECIALISTS_Q, "Verifier failed the proposal", "; ".join(verdict.reasons) or "No reason given")
        return {}

    def submit(st: State):
        c, calc = st["case"], st["calc"]
        try:
            row, _ = d.connector.submit_proposal(c["id"], {
                "proposal": st["proposal"], "verifier_result": "Pass", "has_exception": calc.has_exception,
                "reversible": True, "evidence": st["evidence"]})
            case = d.connector.get_case(c["id"])
        except ConnectorError as e:
            return _handoff(SPECIALISTS_Q, f"CRM refused the proposal: {e.code}", e.message)
        outcome = "auto_approved" if row["status"] == "Approved" else "awaiting_approval"
        return {"result": {"outcome": outcome, "case_ref": c["ref"], "proposal_id": row["proposal_id"], "tier": row["tier"],
                           "amount_pence": row["amount_pence"], "queue": case["queue"], "status": case["status"],
                           "approval_hash": row["proposal_hash"]}}

    def handoff(st: State):
        h, c = st["handoff"], st["case"]
        try:
            d.connector.route_to_queue(c["id"], h["queue"], h["summary"][:4000], h["reason"][:500])
        except ConnectorError as e:
            return {"result": {"outcome": "error", "stage": "handoff", "case_ref": c["ref"], "detail": str(e)}}
        return {"result": {"outcome": "handed_off", "case_ref": c["ref"], "queue": h["queue"], "reason": h["reason"]}}

    def nxt(name: str):
        def route(st: State):
            if st.get("result"):
                return END
            return "handoff" if st.get("handoff") else name
        return route

    g = StateGraph(State)
    for name, fn in [("intake", intake), ("lookup", lookup), ("open_case", open_case), ("verify_identity", verify_identity),
                     ("gather_evidence", gather_evidence), ("calculate", calculate), ("draft", draft), ("verify", verify),
                     ("submit", submit), ("handoff", handoff)]:
        g.add_node(name, fn)
    g.set_entry_point("intake")
    g.add_edge("intake", "lookup")
    g.add_edge("lookup", "open_case")
    chain = ["open_case", "verify_identity", "gather_evidence", "calculate", "draft", "verify", "submit"]
    for a, b in zip(chain, chain[1:]):
        g.add_conditional_edges(a, nxt(b), {b: b, "handoff": "handoff", END: END})
    g.add_conditional_edges("submit", lambda st: "handoff" if st.get("handoff") and not st.get("result") else END,
                            {"handoff": "handoff", END: END})
    g.add_edge("handoff", END)
    return g.compile()


def run_case(deps: Deps, message: InboundMessage) -> dict:
    """Run one inbound message to its end state and return the result summary."""
    final = build_graph(deps).invoke({"message": message})
    return final["result"]
