"""The structured proposal (LLD section 6) and its hash (LLD section 10.2).

Only the fields marked * in the LLD are hashed. Informational fields (reasoning_summary,
confidence, created_at) can change without invalidating an approval.
"""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .hashing import canonical_json, sha256_hex
from .tiers import Action, Direction


class PolicyCitation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    policy_id: str
    version: str
    passage_id: str
    effective_from: date
    effective_to: date | None = None


class CustomerMessage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    template_id: str
    params: dict[str, str]


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: str
    case_id: str
    version: int = Field(ge=1)
    dispute_type: str
    action_type: Action
    amount_pence: int = Field(ge=0)
    direction: Direction
    calc_ref: str | None = None
    policy_citations: list[PolicyCitation] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    customer_message: CustomerMessage
    reasoning_summary: str = Field(default="", max_length=1000)
    confidence: float = 0.0
    created_at: str = ""

    @model_validator(mode="after")
    def _calc_ref_required_for_money(self) -> "Proposal":
        if self.amount_pence != 0 and not self.calc_ref:
            raise ValueError("calc_ref is required when amount_pence is not zero")
        return self


HASHED_FIELDS = (
    "version", "dispute_type", "action_type", "amount_pence", "direction",
    "calc_ref", "policy_citations", "evidence_refs", "customer_message",
)


def hashed_view(p: Proposal) -> dict:
    """The hashed fields as plain JSON types (dates as ISO strings, enums as values)."""
    data = p.model_dump(mode="json", include=set(HASHED_FIELDS))
    # Citations and evidence are sets of facts: order must not change the hash.
    data["policy_citations"] = sorted(
        data["policy_citations"], key=lambda c: (c["policy_id"], c["version"], c["passage_id"])
    )
    data["evidence_refs"] = sorted(data["evidence_refs"])
    return data


def proposal_hash(p: Proposal) -> str:
    """SHA-256 (64 hex characters) over the canonical JSON of the hashed fields."""
    return sha256_hex(canonical_json(hashed_view(p)))


def approval_matches(p: Proposal, approved_hash: str) -> bool:
    """True only if the approval was given for exactly this proposal."""
    return proposal_hash(p) == approved_hash
