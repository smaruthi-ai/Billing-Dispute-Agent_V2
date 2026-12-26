import pytest
from fastapi.testclient import TestClient

from dispute_agent.service import create_service

SECRET = "inbound-secret-0123456789"
BODY = {"message_id": "SVC-1", "customer_ref": "CUST-1001", "text": "billed on an estimate, meter read is lower"}


def test_requires_the_inbound_token(deps):
    c = TestClient(create_service(deps, SECRET))
    assert c.post("/messages", json=BODY).status_code == 401
    assert c.post("/messages", json=BODY, headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert c.get("/health").json()["model"] == "stub"


def test_runs_a_message_and_is_idempotent(deps):
    c = TestClient(create_service(deps, SECRET))
    h = {"Authorization": f"Bearer {SECRET}"}
    first = c.post("/messages", json=BODY, headers=h).json()
    assert first["outcome"] == "awaiting_approval" and first["amount_pence"] == 7425
    assert c.post("/messages", json=BODY, headers=h).json()["outcome"] == "already_processed"


def test_unknown_fields_are_refused(deps):
    c = TestClient(create_service(deps, SECRET))
    r = c.post("/messages", json={**BODY, "amount_pence": 999999}, headers={"Authorization": f"Bearer {SECRET}"})
    assert r.status_code == 422


def test_weak_inbound_token_refused(deps):
    with pytest.raises(RuntimeError):
        create_service(deps, "short")


def test_missing_settings_are_all_named(monkeypatch):
    from dispute_agent.service import app_factory
    for k in ("DISPUTEDESK_API_URL", "DISPUTEDESK_AGENT_TOKEN", "AGENT_INBOUND_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(RuntimeError) as e:
        app_factory()
    for k in ("DISPUTEDESK_API_URL", "DISPUTEDESK_AGENT_TOKEN", "AGENT_INBOUND_TOKEN"):
        assert k in str(e.value)


def test_claude_mode_needs_the_anthropic_key(monkeypatch):
    from dispute_agent.service import check_env
    for k, v in (("DISPUTEDESK_API_URL", "http://x"), ("DISPUTEDESK_AGENT_TOKEN", "t"), ("AGENT_INBOUND_TOKEN", "i"), ("AGENT_MODEL", "claude")):
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        check_env()
