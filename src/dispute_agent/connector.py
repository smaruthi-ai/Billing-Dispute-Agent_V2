"""CRM connector client: the seven DisputeDesk agent actions over HTTP (LLD section 8)."""
from __future__ import annotations

import httpx


class ConnectorError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code, self.message = status, code, message


class CrmConnector:
    """`client` is an httpx.Client whose base URL is the API; tests pass a FastAPI TestClient."""

    def __init__(self, client: httpx.Client, token: str):
        self._c = client
        self._h = {"Authorization": f"Bearer {token}"}

    def _call(self, method: str, path: str, body: dict | None = None) -> tuple[dict, int]:
        r = self._c.request(method, path, headers=self._h, json=body)
        if r.status_code >= 400:
            try:
                err = r.json().get("error", {})
            except Exception:
                err = {}
            raise ConnectorError(r.status_code, err.get("code", "HTTP_ERROR"), err.get("message", r.text[:200]))
        return r.json(), r.status_code

    def create_case(self, body: dict) -> tuple[dict, bool]:
        data, status = self._call("POST", "/api/agent/cases", body)
        return data, status == 201

    def get_case(self, case_id: int) -> dict:
        return self._call("GET", f"/api/agent/cases/{case_id}")[0]

    def update_status(self, case_id: int, status: str) -> dict:
        return self._call("PUT", f"/api/agent/cases/{case_id}/status", {"status": status})[0]

    def add_note(self, case_id: int, text: str) -> dict:
        return self._call("POST", f"/api/agent/cases/{case_id}/notes", {"text": text})[0]

    def submit_proposal(self, case_id: int, body: dict) -> tuple[dict, bool]:
        data, status = self._call("POST", f"/api/agent/cases/{case_id}/proposals", body)
        return data, status == 201

    def get_approval(self, proposal_id: str) -> dict:
        return self._call("GET", f"/api/agent/proposals/{proposal_id}/approval")[0]

    def route_to_queue(self, case_id: int, queue: str, summary: str, reason: str) -> dict:
        return self._call("POST", f"/api/agent/cases/{case_id}/route",
                          {"queue": queue, "summary": summary, "reason": reason})[0]
