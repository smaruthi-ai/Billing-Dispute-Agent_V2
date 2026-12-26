"""Policy citations. A fixed lookup stands in for policy retrieval until the policy store exists."""
from __future__ import annotations

from datetime import date

from dispute_core.proposal import PolicyCitation

_POLICIES = {
    "estimated_read": [PolicyCitation(policy_id="BB-001", version="3", passage_id="BB-001-3-s4", effective_from=date(2025, 4, 1))],
    "back_billing": [PolicyCitation(policy_id="BB-002", version="2", passage_id="BB-002-2-s1", effective_from=date(2025, 4, 1))],
}


def citations_for(dispute_type: str, on: date) -> list[PolicyCitation]:
    return [c for c in _POLICIES.get(dispute_type, []) if c.effective_from <= on and (c.effective_to is None or on <= c.effective_to)]
