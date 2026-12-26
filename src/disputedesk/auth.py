"""Bearer-token sign-in (Step 2 placeholder; single sign-on replaces it for people, Proposed).

Tokens come from the DISPUTEDESK_TOKENS environment variable, never from the repository:
  {"<token>": {"id": "priya", "kind": "person", "role": "advisor"}, ...}
Only SHA-256 hashes of tokens are held in memory. The agent's service account has kind "agent"
and can only reach the seven connector endpoints.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass

from fastapi import Depends, Request

from .errors import ApiError

# Highest approval tier each role may approve: advisor 1, team leader 2, manager 3.
ROLE_MAX_TIER = {"advisor": 1, "complaints_specialist": 1, "vulnerable_team": 1, "team_leader": 2, "manager": 3}
PERSON_ROLES = frozenset(ROLE_MAX_TIER)


@dataclass(frozen=True)
class Principal:
    id: str
    kind: str  # agent | person
    role: str

    @property
    def max_tier(self) -> int:
        return ROLE_MAX_TIER.get(self.role, 0) if self.kind == "person" else 0


def _h(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def load_tokens(raw: str | None = None) -> dict[str, Principal]:
    raw = raw if raw is not None else os.environ.get("DISPUTEDESK_TOKENS")
    if not raw:
        raise RuntimeError("DISPUTEDESK_TOKENS is not set; refusing to start without sign-in configured")
    out = {}
    for token, who in json.loads(raw).items():
        p = Principal(who["id"], who["kind"], who["role"])
        if p.kind not in ("agent", "person") or (p.kind == "person" and p.role not in PERSON_ROLES):
            raise ValueError(f"bad principal for {p.id}")
        out[_h(token)] = p
    return out


def principal(request: Request) -> Principal:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    p = request.app.state.tokens.get(_h(token)) if scheme.lower() == "bearer" and token else None
    if p is None:
        raise ApiError(401, "UNAUTHENTICATED", "Missing or invalid token")
    return p


def agent_only(p: Principal = Depends(principal)) -> Principal:
    if p.kind != "agent":
        raise ApiError(403, "NOT_PERMITTED", "This endpoint is for the agent's service account")
    return p


def person_only(p: Principal = Depends(principal)) -> Principal:
    if p.kind != "person":
        raise ApiError(403, "NOT_PERMITTED", "The agent cannot do this; a signed-in person must")
    return p
