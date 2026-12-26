"""The two model roles: intake (classify a message) and verifier (second opinion on a proposal).

Both return small structured results. Neither can carry a money figure, a tier or customer wording.
`StubModel` needs no network or key; `ClaudeModel` uses Anthropic through langchain-anthropic.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

PROMPT_DIR = Path(__file__).parent / "prompts"
SUPPORTED_TYPES = ("estimated_read", "back_billing")


class Intake(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dispute_type: Literal["estimated_read", "back_billing", "other"]
    confidence: float = Field(ge=0, le=1)
    vulnerability_signals: bool


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result: Literal["Pass", "Fail"]
    reasons: list[str] = Field(default_factory=list, max_length=5)


class ModelClient(Protocol):
    name: str

    def extract_intake(self, text: str) -> Intake: ...
    def verify(self, packet: dict) -> Verdict: ...


class BudgetExceeded(Exception):
    pass


def prompt_version() -> str:
    """Short hash of the prompt files, recorded on each case so a result can be tied to the prompts used."""
    h = hashlib.sha256()
    for p in sorted(PROMPT_DIR.glob("*.md")):
        h.update(p.name.encode() + p.read_bytes())
    return h.hexdigest()[:12]


_VULN_WORDS = ("oxygen", "medical", "dialysis", "disabled", "disability", "bereave", "passed away", "can't afford",
               "cannot afford", "cant afford", "heating or eating", "vulnerable", "carer", "mental health", "elderly")


def vulnerability_keywords(text: str) -> bool:
    """Deterministic backstop: code ORs this with the model's signal, so the model can only add caution."""
    t = text.lower()
    return any(w in t for w in _VULN_WORDS)


class StubModel:
    """Rule-based stand-in: no network, no cost, same interface. Used for tests and the offline demo."""
    name = "stub"

    def extract_intake(self, text: str) -> Intake:
        t = text.lower()
        if "estimate" in t or "meter read" in t or "reading" in t:
            return Intake(dispute_type="estimated_read", confidence=0.9, vulnerability_signals=vulnerability_keywords(t))
        if "back-bill" in t or "back bill" in t or "over a year" in t or "12 months" in t or "last year" in t:
            return Intake(dispute_type="back_billing", confidence=0.9, vulnerability_signals=vulnerability_keywords(t))
        return Intake(dispute_type="other", confidence=0.4, vulnerability_signals=vulnerability_keywords(t))

    def verify(self, packet: dict) -> Verdict:
        reasons = []
        calc, prop = packet["calc"], packet["proposal"]
        if prop["amount_pence"] != calc["amount_pence"]:
            reasons.append("Proposal amount differs from the calculated amount")
        if prop["direction"] != "favours_customer":
            reasons.append("Adjustment does not favour the customer")
        if not prop["policy_citations"]:
            reasons.append("No policy citation")
        if prop["dispute_type"] != calc["dispute_type"]:
            reasons.append("Dispute type does not match the calculation")
        return Verdict(result="Fail" if reasons else "Pass", reasons=reasons)


class ClaudeModel:
    """Anthropic Claude. The agent model and the verifier model must be different models.

    The key is read from ANTHROPIC_API_KEY by the Anthropic client; this module never sees or prints it.
    Cost guards: small max_tokens, temperature 0, a hard cap on calls per instance, token usage recorded.
    """

    def __init__(self, agent_model: str | None = None, verifier_model: str | None = None,
                 max_calls: int = 20, max_tokens: int = 400, chat_factory=None):
        self.agent_model = agent_model or os.environ.get("ANTHROPIC_AGENT_MODEL", "claude-haiku-5-5")
        self.verifier_model = verifier_model or os.environ.get("ANTHROPIC_VERIFIER_MODEL", "claude-sonnet-5-5")
        if self.agent_model == self.verifier_model:
            raise ValueError("The verifier must use a different model from the agent")
        self.name = f"claude({self.agent_model}/{self.verifier_model})"
        self.max_calls, self.calls, self.usage = max_calls, 0, []
        if chat_factory is None:
            if not os.environ.get("ANTHROPIC_API_KEY"):
                raise RuntimeError("ANTHROPIC_API_KEY is not set (put it in .env and load it; never paste it in chat)")
            from langchain_anthropic import ChatAnthropic

            def chat_factory(model: str):
                return ChatAnthropic(model=model, temperature=0, max_tokens=max_tokens, timeout=30, max_retries=2)
        self._intake = chat_factory(self.agent_model)
        self._verifier = chat_factory(self.verifier_model)

    def _ask(self, chat, schema, system: str, user: str):
        if self.calls >= self.max_calls:
            raise BudgetExceeded(f"model call limit of {self.max_calls} reached")
        self.calls += 1
        out = chat.with_structured_output(schema, include_raw=True).invoke([("system", system), ("human", user)])
        raw = out.get("raw")
        self.usage.append(getattr(raw, "usage_metadata", None) or {})
        if out.get("parsing_error") or out.get("parsed") is None:
            raise ValueError("model output did not match the required structure")
        return schema.model_validate(out["parsed"]) if not isinstance(out["parsed"], schema) else out["parsed"]

    def extract_intake(self, text: str) -> Intake:
        system = (PROMPT_DIR / "intake.md").read_text(encoding="utf-8")
        return self._ask(self._intake, Intake, system, f"<customer_message>\n{text[:4000]}\n</customer_message>")

    def verify(self, packet: dict) -> Verdict:
        system = (PROMPT_DIR / "verifier.md").read_text(encoding="utf-8")
        return self._ask(self._verifier, Verdict, system, json.dumps(packet, sort_keys=True, default=str))
