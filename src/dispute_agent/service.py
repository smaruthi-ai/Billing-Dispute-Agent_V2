"""HTTP front door for the agent: POST /messages runs one inbound customer message through the graph.

Deployed as its own Render service. Settings come from environment variables; secrets are never in code:
  AGENT_INBOUND_TOKEN      secret callers must send as a Bearer token (required)
  DISPUTEDESK_API_URL      base URL of the DisputeDesk API (required)
  DISPUTEDESK_AGENT_TOKEN  the agent-svc token for that API (required)
  AGENT_MODEL              "stub" (default, free) or "claude" (needs ANTHROPIC_API_KEY)
"""
from __future__ import annotations

import hmac
import os
from datetime import date

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from .connector import CrmConnector
from .graph import Deps, InboundMessage, run_case
from .model import ClaudeModel, StubModel
from .source import SyntheticSource

_bearer = HTTPBearer(auto_error=False)


class MessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_id: str = Field(min_length=1, max_length=200)
    customer_ref: str = Field(min_length=1, max_length=100)
    channel: str = Field(default="email", min_length=1, max_length=30)
    text: str = Field(min_length=1, max_length=4000)


REQUIRED_ENV = ("DISPUTEDESK_API_URL", "DISPUTEDESK_AGENT_TOKEN", "AGENT_INBOUND_TOKEN")


def check_env() -> None:
    """Fail at start-up with every missing setting named, instead of one KeyError at a time."""
    missing = [k for k in REQUIRED_ENV if not os.environ.get(k, "").strip()]
    if os.environ.get("AGENT_MODEL") == "claude" and not os.environ.get("ANTHROPIC_API_KEY", "").strip():
        missing.append("ANTHROPIC_API_KEY")
    if missing:
        raise RuntimeError("Missing environment variables: " + ", ".join(missing)
                           + ". Set them in the Render dashboard under Environment.")


def deps_from_env() -> Deps:
    check_env()
    kind = os.environ.get("AGENT_MODEL", "stub")
    if kind not in ("stub", "claude"):
        raise RuntimeError("AGENT_MODEL must be 'stub' or 'claude'")
    client = httpx.Client(base_url=os.environ["DISPUTEDESK_API_URL"], timeout=30)
    return Deps(CrmConnector(client, os.environ["DISPUTEDESK_AGENT_TOKEN"]), SyntheticSource(),
                ClaudeModel() if kind == "claude" else StubModel(), date.today)


def create_service(deps: Deps, inbound_token: str) -> FastAPI:
    if len(inbound_token) < 16:
        raise RuntimeError("AGENT_INBOUND_TOKEN must be at least 16 characters")
    app = FastAPI(title="Billing Dispute Agent", docs_url=None, redoc_url=None)
    app.state.deps = deps

    def caller(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> None:
        if cred is None or not hmac.compare_digest(cred.credentials.encode(), inbound_token.encode()):
            raise HTTPException(401, "Missing or invalid token")

    @app.get("/health")
    def health():
        return {"status": "ok", "model": deps.model.name}

    @app.post("/messages", dependencies=[Depends(caller)])
    def messages(body: MessageIn, request: Request):
        return run_case(request.app.state.deps, InboundMessage(body.message_id, body.customer_ref, body.channel, body.text))

    return app


def app_factory() -> FastAPI:
    check_env()
    return create_service(deps_from_env(), os.environ["AGENT_INBOUND_TOKEN"])
