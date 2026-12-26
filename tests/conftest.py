import pytest

from dispute_core.config import load_config
from dispute_core.proposal import CustomerMessage, PolicyCitation, Proposal
from dispute_core.tiers import Action, Direction


@pytest.fixture(scope="session")
def cfg():
    return load_config()


@pytest.fixture
def make_proposal():
    def _make(**over):
        base = dict(
            proposal_id="p-1", case_id="DC-0001", version=1, dispute_type="back_bill",
            action_type=Action.BACK_BILLING_REDUCTION, amount_pence=42000,
            direction=Direction.FAVOURS_CUSTOMER, calc_ref="CALC-2026-000123",
            policy_citations=[PolicyCitation(policy_id="BB-001", version="3", passage_id="BB-001-3-s4",
                                             effective_from="2025-04-01")],
            evidence_refs=["EV-1", "EV-2"],
            customer_message=CustomerMessage(template_id="TPL-BB-APPROVED-01",
                                             params={"amount_gbp": "420.00", "period": "Jan to Mar 2026"}),
            reasoning_summary="Billed late; 12-month limit applied.", confidence=0.8,
            created_at="2026-12-26T10:00:00Z",
        )
        base.update(over)
        return Proposal(**base)
    return _make
