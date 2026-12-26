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
