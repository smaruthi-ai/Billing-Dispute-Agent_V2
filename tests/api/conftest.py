import json
import os
from dataclasses import replace
from datetime import date

import pytest
from fastapi.testclient import TestClient

from disputedesk.auth import load_tokens
from disputedesk.main import create_app
from dispute_core.config import load_config

TOKENS = {
    "t-agent": {"id": "agent-svc", "kind": "agent", "role": "agent"},
    "t-advisor": {"id": "priya", "kind": "person", "role": "advisor"},
    "t-lead": {"id": "marcus", "kind": "person", "role": "team_leader"},
    "t-mgr": {"id": "elena", "kind": "person", "role": "manager"},
}
TODAY = date(2026, 12, 26)


def make_client(cfg=None, today=TODAY):
    url = os.environ.get("TEST_DATABASE_URL", "sqlite://")  # set to a PostgreSQL URL to run against Postgres
    app = create_app(database_url=url, tokens=load_tokens(json.dumps(TOKENS)), cfg=cfg or load_config(), today=lambda: today)
    if not url.startswith("sqlite"):  # fresh tables for each test on a shared server
        from disputedesk.db import Base
        with app.state.engine.begin() as c:
            c.exec_driver_sql("DROP TABLE IF EXISTS audit_event, case_note, dispute_evidence, dispute_proposal, case_ CASCADE")
        from disputedesk.db import init_db
        init_db(app.state.engine)
    return TestClient(app)


@pytest.fixture
def client():
    return make_client()


@pytest.fixture
def auto_client():
    cfg = replace(load_config(), auto_action_enabled=True, auto_action_dispute_types=frozenset({"estimated_read"}))
    return make_client(cfg)


def H(name):
    return {"Authorization": f"Bearer t-{name}"}


AGENT, ADVISOR, LEAD, MGR = H("agent"), H("advisor"), H("lead"), H("mgr")


def new_case(c, dispute_type="estimated_read", amount=41250, **kw):
    r = c.post("/api/agent/cases", headers=AGENT, json={
        "customer_ref": "CUST-1", "customer_name": "Test Customer", "dispute_type": dispute_type, "channel": "email",
        "disputed_amount_pence": amount, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def to_evidence_gathered(c, cid):
    for st in ("Verified", "Evidence Gathered"):
        r = c.put(f"/api/agent/cases/{cid}/status", headers=AGENT, json={"status": st})
        assert r.status_code == 200, r.text


def proposal_body(case_ref, amount_pence=41250, action="bill_adjustment", pid="P-1", direction="favours_customer", **extra):
    return {"proposal": {
        "proposal_id": pid, "case_id": case_ref, "version": 1, "dispute_type": "estimated_read", "action_type": action,
        "amount_pence": amount_pence, "direction": direction, "calc_ref": "CALC-2026-000123",
        "policy_citations": [{"policy_id": "BB-001", "version": "3", "passage_id": "BB-001-3-s4", "effective_from": "2025-04-01"}],
        "evidence_refs": ["EV-1"],
        "customer_message": {"template_id": "TPL-ADJ-01", "params": {"amount_gbp": f"{amount_pence // 100}.{amount_pence % 100:02d}"}},
        "reasoning_summary": "Billed on an estimate; smart read is lower."},
        "verifier_result": "Pass",
        "evidence": [{"evidence_type": "bill", "source_system": "billing", "reference": "INV-1", "summary": "Quarterly bill"}],
        **extra}


def submit(c, cid, ref, **kw):
    to_evidence_gathered(c, cid)
    r = c.post(f"/api/agent/cases/{cid}/proposals", headers=AGENT, json=proposal_body(ref, **kw))
    assert r.status_code == 201, r.text
    return r.json()
