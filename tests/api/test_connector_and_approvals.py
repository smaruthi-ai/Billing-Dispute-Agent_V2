import pytest

from .conftest import ADVISOR, AGENT, LEAD, MGR, make_client, new_case, proposal_body, submit, to_evidence_gathered


def case(c, cid, headers=LEAD):
    return c.get(f"/api/cases/{cid}", headers=headers).json()


# ---------------------------------------------------------------- sign-in and separation of duties

def test_health_is_open_but_everything_else_needs_a_token(client):
    assert client.get("/health").status_code == 200
    assert client.get("/api/cases").status_code == 401
    assert client.get("/api/cases", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.post("/api/agent/cases", json={}).status_code == 401


def test_agent_token_cannot_reach_people_endpoints(client):
    cs = new_case(client)
    p = submit(client, cs["id"], cs["ref"])
    for method, url, body in [
        ("post", f"/api/proposals/{p['proposal_id']}/approve", {"proposal_hash": p["proposal_hash"]}),
        ("post", f"/api/proposals/{p['proposal_id']}/reject", {"reason": "x"}),
        ("post", f"/api/proposals/{p['proposal_id']}/edit", {"amount_pence": 1, "reason": "x"}),
        ("post", f"/api/cases/{cs['id']}/final-response", None),
        ("post", f"/api/cases/{cs['id']}/resolve", None),
        ("get", "/api/cases", None),
    ]:
        r = getattr(client, method)(url, headers=AGENT, **({"json": body} if body else {}))
        assert r.status_code == 403 and r.json()["error"]["code"] == "NOT_PERMITTED", url


def test_person_token_cannot_use_the_agent_connector(client):
    r = client.post("/api/agent/cases", headers=LEAD, json={"customer_ref": "C", "dispute_type": "x", "channel": "web"})
    assert r.status_code == 403


# ---------------------------------------------------------------- the seven connector actions

def test_create_case_is_idempotent_on_source_message_id(client):
    body = {"source_message_id": "msg-1", "customer_ref": "C1", "dispute_type": "estimated_read", "channel": "email"}
    a = client.post("/api/agent/cases", headers=AGENT, json=body)
    b = client.post("/api/agent/cases", headers=AGENT, json=body)
    assert (a.status_code, b.status_code) == (201, 200) and a.json()["id"] == b.json()["id"]
    assert a.json()["status"] == "New"


def test_unknown_and_invalid_fields_are_rejected(client):
    r = client.post("/api/agent/cases", headers=AGENT, json={"customer_ref": "C", "dispute_type": "x", "channel": "web", "is_admin": True})
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_INPUT"
    r = client.post("/api/agent/cases", headers=AGENT, json={"customer_ref": "C", "dispute_type": "x", "channel": "web", "disputed_amount_pence": -5})
    assert r.status_code == 422


def test_get_case_returns_case_evidence_and_proposals(client):
    cs = new_case(client)
    submit(client, cs["id"], cs["ref"])
    got = client.get(f"/api/agent/cases/{cs['id']}", headers=AGENT).json()
    assert got["evidence"][0]["reference"] == "INV-1" and got["proposals"][0]["proposal_id"] == "P-1"
    assert client.get("/api/agent/cases/999", headers=AGENT).status_code == 404


def test_agent_can_only_set_the_early_statuses(client):
    cs = new_case(client)
    for bad in ("Proposed", "Awaiting Approval", "Approved", "Customer Notified"):
        r = client.put(f"/api/agent/cases/{cs['id']}/status", headers=AGENT, json={"status": bad})
        assert r.status_code == 403, bad
    assert client.put(f"/api/agent/cases/{cs['id']}/status", headers=AGENT, json={"status": "Handed Off"}).status_code == 422
    # cannot skip a stage
    r = client.put(f"/api/agent/cases/{cs['id']}/status", headers=AGENT, json={"status": "Evidence Gathered"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "NOT_PERMITTED_FOR_STAGE"


def test_add_note_and_length_limit(client):
    cs = new_case(client)
    assert client.post(f"/api/agent/cases/{cs['id']}/notes", headers=AGENT, json={"text": "Evidence gathered."}).status_code == 201
    assert client.post(f"/api/agent/cases/{cs['id']}/notes", headers=AGENT, json={"text": "x" * 4001}).status_code == 422
    assert case(client, cs["id"])["notes"][0]["author_kind"] == "agent"


def test_route_to_queue_hands_off_with_summary(client):
    cs = new_case(client)
    r = client.post(f"/api/agent/cases/{cs['id']}/route", headers=AGENT,
                    json={"queue": "Complaints Specialists", "summary": "Customer mentions the Ombudsman.", "reason": "Ombudsman"})
    assert r.status_code == 200 and r.json()["status"] == "Handed Off" and r.json()["queue"] == "Complaints Specialists"
    assert client.post(f"/api/agent/cases/{cs['id']}/route", headers=AGENT, json={"queue": "Nope", "summary": "s", "reason": "r"}).status_code == 422
    # a handed-off case cannot go back to the agent's normal flow
    assert client.put(f"/api/agent/cases/{cs['id']}/status", headers=AGENT, json={"status": "Verified"}).status_code == 409


# ---------------------------------------------------------------- proposals, tiers and approval

def test_tier_two_waits_for_a_team_leader_and_the_agent_cannot_approve(client):
    cs = new_case(client)
    p = submit(client, cs["id"], cs["ref"], amount_pence=41250)          # GBP 412.50 bill adjustment: tier 2
    assert p["tier"] == 2 and p["status"] == "Submitted"
    assert case(client, cs["id"])["status"] == "Awaiting Approval" and case(client, cs["id"])["queue"] == "Team Leader Approvals"
    r = client.post(f"/api/proposals/{p['proposal_id']}/approve", headers=ADVISOR, json={"proposal_hash": p["proposal_hash"]})
    assert r.status_code == 403 and "team leader" in r.json()["error"]["message"]
    r = client.post(f"/api/proposals/{p['proposal_id']}/approve", headers=LEAD, json={"proposal_hash": p["proposal_hash"]})
    assert r.status_code == 200 and r.json()["status"] == "Approved" and r.json()["approved_by"] == "marcus"
    st = client.get(f"/api/agent/proposals/{p['proposal_id']}/approval", headers=AGENT).json()
    assert st["approval_valid"] is True and st["approved_hash"] == p["proposal_hash"]


def test_tier_three_needs_a_manager(client):
    cs = new_case(client, dispute_type="back_bill", amount=184000)
    p = submit(client, cs["id"], cs["ref"], amount_pence=184000, action="back_billing_reduction")
    assert p["tier"] == 3 and case(client, cs["id"])["queue"] == "Manager Approvals"
    assert client.post(f"/api/proposals/{p['proposal_id']}/approve", headers=LEAD, json={"proposal_hash": p["proposal_hash"]}).status_code == 403
    assert client.post(f"/api/proposals/{p['proposal_id']}/approve", headers=MGR, json={"proposal_hash": p["proposal_hash"]}).status_code == 200


def test_assist_mode_tier_one_still_needs_a_person(client):
    cs = new_case(client, amount=6420)
    p = submit(client, cs["id"], cs["ref"], amount_pence=6420)           # tier 1, but auto-action is off by default
    assert p["tier"] == 1 and p["auto_eligible"] is False and case(client, cs["id"])["status"] == "Awaiting Approval"
    assert client.post(f"/api/proposals/{p['proposal_id']}/approve", headers=ADVISOR, json={"proposal_hash": p["proposal_hash"]}).status_code == 200


def test_limited_auto_applies_tier_one_only_for_enabled_types(auto_client):
    c = auto_client
    cs = new_case(c, dispute_type="estimated_read", amount=6420)
    p = submit(c, cs["id"], cs["ref"], amount_pence=6420)
    assert p["status"] == "Approved" and p["approval_mode"] == "auto" and case(c, cs["id"])["status"] == "Approved"
    other = new_case(c, dispute_type="wrong_tariff", amount=6420)
    to_evidence_gathered(c, other["id"])
    body = proposal_body(other["ref"], amount_pence=6420, pid="P-2")
    body["proposal"]["dispute_type"] = "wrong_tariff"
    r = c.post(f"/api/agent/cases/{other['id']}/proposals", headers=AGENT, json=body).json()
    assert r["status"] == "Submitted"                                     # type not enabled: a person decides
    big = new_case(c, dispute_type="estimated_read", amount=41250)
    assert submit(c, big["id"], big["ref"], amount_pence=41250, pid="P-3")["status"] == "Submitted"  # tier 2 never auto


def test_a_final_response_always_needs_a_person(auto_client):
    c = auto_client
    cs = new_case(c, amount=6420)
    submit(c, cs["id"], cs["ref"], amount_pence=6420)                    # auto-approved
    assert c.post(f"/api/cases/{cs['id']}/final-response", headers=AGENT).status_code == 403
    r = c.post(f"/api/cases/{cs['id']}/final-response", headers=ADVISOR)
    assert r.status_code == 200 and r.json()["status"] == "Customer Notified" and r.json()["signed_off_by"] == "priya"
    assert c.post(f"/api/cases/{cs['id']}/resolve", headers=ADVISOR).json()["status"] == "Resolved"


def test_final_response_needs_an_approved_proposal(client):
    cs = new_case(client)
    p = submit(client, cs["id"], cs["ref"])
    r = client.post(f"/api/cases/{cs['id']}/final-response", headers=LEAD)
    assert r.status_code == 409 and r.json()["error"]["code"] == "NOT_PERMITTED_FOR_STAGE"
    assert p["status"] == "Submitted"


def test_stale_hash_is_refused(client):
    cs = new_case(client)
    p = submit(client, cs["id"], cs["ref"])
    r = client.post(f"/api/proposals/{p['proposal_id']}/approve", headers=LEAD, json={"proposal_hash": "0" * 64})
    assert r.status_code == 409 and r.json()["error"]["code"] == "CONFLICT"
    assert case(client, cs["id"])["status"] == "Awaiting Approval"


def test_tampered_stored_proposal_cannot_be_approved(client):
    cs = new_case(client)
    p = submit(client, cs["id"], cs["ref"])
    from disputedesk.db import Proposal
    with client.app.state.sessionmaker() as s:
        row = s.get(Proposal, p["proposal_id"])
        body = dict(row.body); body["amount_pence"] = 999999
        row.body = body
        s.commit()
    r = client.post(f"/api/proposals/{p['proposal_id']}/approve", headers=LEAD, json={"proposal_hash": p["proposal_hash"]})
    assert r.status_code == 409 and "no longer matches" in r.json()["error"]["message"]
    assert client.get(f"/api/agent/proposals/{p['proposal_id']}/approval", headers=AGENT).json()["approval_valid"] is False


def test_edit_creates_a_new_version_and_voids_the_old_hash(client):
    cs = new_case(client)
    p = submit(client, cs["id"], cs["ref"], amount_pence=41250)
    r = client.post(f"/api/proposals/{p['proposal_id']}/edit", headers=ADVISOR, json={"amount_pence": 20000, "reason": "Reduce"})
    assert r.status_code == 403                                           # advisor cannot edit a tier 2 proposal
    r = client.post(f"/api/proposals/{p['proposal_id']}/edit", headers=LEAD, json={"amount_pence": 20000, "reason": "Smart read supports £200"})
    assert r.status_code == 201
    new = r.json()
    assert new["version"] == 2 and new["proposal_id"] == "P-1-v2" and new["proposal_hash"] != p["proposal_hash"]
    assert new["customer_message"]["params"]["amount_gbp"] == "200.00" and new["verifier_result"] == "Person-edited"
    detail = case(client, cs["id"])
    assert detail["status"] == "Awaiting Approval" and [x["status"] for x in detail["proposals"]] == ["Superseded", "Submitted"]
    # approving the superseded one, or the new one with the old hash, is refused
    assert client.post(f"/api/proposals/{p['proposal_id']}/approve", headers=LEAD, json={"proposal_hash": p["proposal_hash"]}).status_code == 409
    assert client.post(f"/api/proposals/{new['proposal_id']}/approve", headers=LEAD, json={"proposal_hash": p["proposal_hash"]}).status_code == 409
    assert client.post(f"/api/proposals/{new['proposal_id']}/approve", headers=LEAD, json={"proposal_hash": new["proposal_hash"]}).status_code == 200


def test_edit_recomputes_the_tier(client):
    cs = new_case(client)
    p = submit(client, cs["id"], cs["ref"], amount_pence=41250)           # tier 2
    new = client.post(f"/api/proposals/{p['proposal_id']}/edit", headers=LEAD, json={"amount_pence": 5000, "reason": "r"}).json()
    assert new["tier"] == 1 and new["auto_eligible"] is False             # an edited proposal never auto-applies
    assert case(client, cs["id"])["status"] == "Awaiting Approval"


def test_rejecting_hands_the_case_to_specialists_with_the_reason(client):
    cs = new_case(client)
    p = submit(client, cs["id"], cs["ref"])
    r = client.post(f"/api/proposals/{p['proposal_id']}/reject", headers=LEAD, json={"reason": "Smart read disputed"})
    assert r.status_code == 200 and r.json()["status"] == "Rejected"
    d = case(client, cs["id"])
    assert d["status"] == "Handed Off" and d["queue"] == "Complaints Specialists" and "Smart read disputed" in d["handoff_reason"]
    assert client.post(f"/api/cases/{cs['id']}/take", headers=ADVISOR).json()["owner"] == "priya"
    assert client.post(f"/api/proposals/{p['proposal_id']}/reject", headers=LEAD, json={"reason": "again"}).status_code == 409


# ---------------------------------------------------------------- stage and input rules

def test_proposal_must_come_at_the_right_stage(client):
    cs = new_case(client)
    r = client.post(f"/api/agent/cases/{cs['id']}/proposals", headers=AGENT, json=proposal_body(cs["ref"]))
    assert r.status_code == 409 and r.json()["error"]["code"] == "NOT_PERMITTED_FOR_STAGE"


@pytest.mark.parametrize("mutate,expected", [
    (lambda b: b.update(verifier_result="Fail"), 422),
    (lambda b: b["proposal"].update(action_type="final_response"), 422),
    (lambda b: b["proposal"].update(version=2), 422),
    (lambda b: b["proposal"].update(case_id="DC-9999"), 422),
    (lambda b: b["proposal"].update(calc_ref=None), 422),
    (lambda b: b["proposal"].update(amount_pence=-1), 422),
    (lambda b: b["proposal"].update(surprise=1), 422),
])
def test_bad_proposals_are_refused(client, mutate, expected):
    cs = new_case(client)
    to_evidence_gathered(client, cs["id"])
    body = proposal_body(cs["ref"])
    mutate(body)
    r = client.post(f"/api/agent/cases/{cs['id']}/proposals", headers=AGENT, json=body)
    assert r.status_code == expected, r.text
    assert case(client, cs["id"])["status"] == "Evidence Gathered"        # nothing half-applied


def test_resubmitting_the_same_proposal_is_idempotent_but_a_different_one_conflicts(client):
    cs = new_case(client)
    submit(client, cs["id"], cs["ref"])
    again = client.post(f"/api/agent/cases/{cs['id']}/proposals", headers=AGENT, json=proposal_body(cs["ref"]))
    assert again.status_code == 200
    other = client.post(f"/api/agent/cases/{cs['id']}/proposals", headers=AGENT, json=proposal_body(cs["ref"], amount_pence=100))
    assert other.status_code == 409


def test_reject_action_is_never_tier_one_and_against_customer_needs_a_person(client):
    cs = new_case(client)
    p = submit(client, cs["id"], cs["ref"], amount_pence=0, action="reject_dispute", direction="against_customer")
    assert p["tier"] == 2


def test_vulnerable_customer_stops_the_agent(client):
    cs = new_case(client, vulnerability_flag=True)
    assert client.put(f"/api/agent/cases/{cs['id']}/status", headers=AGENT, json={"status": "Verified"}).status_code == 403
    r = client.post(f"/api/agent/cases/{cs['id']}/proposals", headers=AGENT, json=proposal_body(cs["ref"]))
    assert r.status_code == 403
    r = client.post(f"/api/agent/cases/{cs['id']}/route", headers=AGENT,
                    json={"queue": "Vulnerable Customers", "summary": "Medical equipment at home.", "reason": "Vulnerability"})
    assert r.status_code == 200 and r.json()["queue"] == "Vulnerable Customers"


def test_actions_on_one_case_are_summed_for_the_tier(client):
    from disputedesk.db import Case, Proposal
    from disputedesk.services import case_history
    from dispute_core.tiers import Action
    cs = new_case(client)
    with client.app.state.sessionmaker() as s:
        c = s.get(Case, cs["id"])
        for i, st in enumerate(["Approved", "Approved", "Rejected", "Superseded"]):
            s.add(Proposal(id=f"H-{i}", case_id=c.id, version=1, status=st, action_type="bill_adjustment", amount_pence=3000,
                           body={}, proposal_hash="0" * 64, tier=1, verifier_result="Pass", created_at="2026-01-01"))
        s.commit()
        s.refresh(c)
        assert case_history(s, c) == {Action.BILL_ADJUSTMENT: 6000}      # only approved ones count
        assert case_history(s, c, exclude="H-0") == {Action.BILL_ADJUSTMENT: 3000}


# ---------------------------------------------------------------- queues, clock, audit

def test_queues_endpoint_counts_waiting_work(client):
    a = new_case(client); submit(client, a["id"], a["ref"])
    b = new_case(client, dispute_type="back_bill", amount=184000); submit(client, b["id"], b["ref"], amount_pence=184000, action="back_billing_reduction", pid="P-2")
    q = client.get("/api/queues", headers=LEAD).json()
    assert q["Team Leader Approvals"]["Awaiting Approval"] == 1 and q["Manager Approvals"]["Awaiting Approval"] == 1


def test_complaint_clock_warns_at_week_six_and_breaches_at_eight():
    from datetime import date
    from .conftest import TODAY
    c = make_client()
    young = new_case(c, complaint_start_date=str(date(2026, 12, 20)))
    warn = new_case(c, complaint_start_date=str(date.fromordinal(TODAY.toordinal() - 42)))
    late = new_case(c, complaint_start_date=str(date.fromordinal(TODAY.toordinal() - 56)))
    alerts = {a["id"]: a["complaint_clock"] for a in c.get("/api/alerts/complaint-clock", headers=LEAD).json()}
    assert young["id"] not in alerts
    assert alerts[warn["id"]]["warning"] and not alerts[warn["id"]]["breached"]
    assert alerts[late["id"]]["breached"]


def test_audit_trail_is_complete_and_chained(client):
    cs = new_case(client)
    p = submit(client, cs["id"], cs["ref"])
    client.post(f"/api/proposals/{p['proposal_id']}/approve", headers=LEAD, json={"proposal_hash": p["proposal_hash"]})
    client.post(f"/api/cases/{cs['id']}/final-response", headers=ADVISOR)
    trail = client.get(f"/api/audit/{cs['id']}", headers=LEAD).json()
    kinds = [e["event_type"] for e in trail["events"]]
    assert trail["problems"] == []
    for needed in ("proposal_created", "verifier_result", "approval_submitted", "approval_decision", "message_out", "state_change"):
        assert needed in kinds
    actors = {e["actor"] for e in trail["events"]}
    assert {"agent:agent-svc", "human:marcus", "human:priya", "system:disputedesk"} <= actors
    assert client.get("/api/audit-verify", headers=LEAD).json()["problems"] == []


def test_audit_table_refuses_changes_and_detects_tampering(client):
    from sqlalchemy import text
    from disputedesk.db import AuditEntry
    cs = new_case(client)
    with client.app.state.engine.connect() as conn:
        with pytest.raises(Exception, match="insert-only"):
            conn.execute(text("UPDATE audit_event SET actor_id = 'mallory'"))
        conn.rollback()
        with pytest.raises(Exception, match="insert-only"):
            conn.execute(text("DELETE FROM audit_event"))
        conn.rollback()
    with client.app.state.sessionmaker() as s:
        e = s.query(AuditEntry).first()
        e.actor_id = "mallory"
        with pytest.raises(RuntimeError, match="insert-only"):
            s.flush()
        s.rollback()
    # an attacker who drops the trigger and edits a row is still caught by the chain
    with client.app.state.engine.begin() as conn:
        if conn.dialect.name == "sqlite":
            conn.execute(text("DROP TRIGGER audit_event_no_update"))
        else:
            conn.execute(text("DROP TRIGGER audit_event_no_change ON audit_event"))
        conn.execute(text("UPDATE audit_event SET actor_id = 'mallory' WHERE seq = 1"))
    problems = client.get("/api/audit-verify", headers=LEAD).json()["problems"]
    assert problems and any("changed" in p for p in problems)
    assert client.get(f"/api/audit/{cs['id']}", headers=LEAD).json()["problems"]


def test_app_refuses_to_start_without_tokens(monkeypatch):
    from disputedesk.auth import load_tokens
    monkeypatch.delenv("DISPUTEDESK_TOKENS", raising=False)
    with pytest.raises(RuntimeError, match="DISPUTEDESK_TOKENS"):
        load_tokens()
