"""Request bodies. Unknown fields are rejected so nothing slips through the connector."""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from dispute_core.proposal import Proposal
from dispute_core.states import Status

from .services import Queue


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvidenceIn(Strict):
    evidence_type: str = Field(min_length=1, max_length=30)
    source_system: str = Field(min_length=1, max_length=50)
    period: str = Field(default="", max_length=60)
    reference: str = Field(min_length=1, max_length=100)
    summary: str = Field(min_length=1, max_length=2000)


class CaseCreate(Strict):
    source_message_id: str | None = Field(default=None, max_length=200)
    customer_ref: str = Field(min_length=1, max_length=100)
    customer_name: str = Field(default="", max_length=200)
    dispute_type: str = Field(min_length=1, max_length=50)
    channel: str = Field(min_length=1, max_length=30)
    disputed_amount_pence: int = Field(default=0, ge=0)
    period_start: date | None = None
    period_end: date | None = None
    complaint_start_date: date | None = None
    vulnerability_flag: bool = False


class StatusUpdate(Strict):
    status: Status


class NoteIn(Strict):
    text: str = Field(min_length=1, max_length=4000)


class ProposalSubmit(Strict):
    proposal: Proposal
    verifier_result: Literal["Pass", "Fail"]
    has_exception: bool = False
    reversible: bool = True
    evidence: list[EvidenceIn] = Field(default_factory=list)


class RouteIn(Strict):
    queue: Queue
    summary: str = Field(min_length=1, max_length=4000)
    reason: str = Field(min_length=1, max_length=500)


class ApproveIn(Strict):
    proposal_hash: str = Field(min_length=64, max_length=64)


class ReasonIn(Strict):
    reason: str = Field(min_length=1, max_length=1000)


class EditIn(Strict):
    amount_pence: int = Field(ge=0)
    calc_ref: str | None = None
    reason: str = Field(min_length=1, max_length=1000)
