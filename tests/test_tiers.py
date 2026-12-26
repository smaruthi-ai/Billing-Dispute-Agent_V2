import pytest

from dispute_core.config import Band, Config, load_config
from dispute_core.tiers import Action, Direction, Tier, determine_tier

FAV = Direction.FAVOURS_CUSTOMER


def tier(cfg, action, amount, *, direction=FAV, exc=False, rev=True, hist=None):
    return determine_tier(action=action, amount_pence=amount, direction=direction,
                          has_exception=exc, reversible=rev, case_history=hist or {}, cfg=cfg)


def test_config_loads_prd_values(cfg):
    assert cfg.limits["bill_adjustment"] == Band(10000, 100000)
    assert cfg.limits["goodwill_credit"] == Band(3000, 15000)
    assert cfg.limits["back_billing_reduction"] == Band(50000, None)
    assert cfg.limits["refund"] == Band(25000, None, True)
    assert cfg.auto_action_enabled is False
    assert cfg.always_person == {"reject_dispute", "final_response"}


# (action, amount, expected): at, one penny over, and well over each limit
BOUNDARIES = [
    (Action.BILL_ADJUSTMENT, 0, Tier.ONE),
    (Action.BILL_ADJUSTMENT, 10000, Tier.ONE),
    (Action.BILL_ADJUSTMENT, 10001, Tier.TWO),
    (Action.BILL_ADJUSTMENT, 100000, Tier.TWO),
    (Action.BILL_ADJUSTMENT, 100001, Tier.THREE),
    (Action.GOODWILL_CREDIT, 3000, Tier.ONE),
    (Action.GOODWILL_CREDIT, 3001, Tier.TWO),
    (Action.GOODWILL_CREDIT, 15000, Tier.TWO),
    (Action.GOODWILL_CREDIT, 15001, Tier.THREE),
    (Action.BACK_BILLING_REDUCTION, 50000, Tier.ONE),
    (Action.BACK_BILLING_REDUCTION, 50001, Tier.THREE),   # no tier-2 band
    (Action.REFUND, 25000, Tier.ONE),
    (Action.REFUND, 25001, Tier.TWO),                     # team leader, no upper cap
    (Action.REFUND, 10**9, Tier.TWO),
]


@pytest.mark.parametrize("action,amount,expected", BOUNDARIES)
def test_limit_boundaries(cfg, action, amount, expected):
    assert tier(cfg, action, amount) == expected


def test_reject_is_never_agent_alone(cfg):
    for amount in (0, 1, 10**9):
        assert tier(cfg, Action.REJECT_DISPUTE, amount, direction=Direction.AGAINST_CUSTOMER) >= Tier.TWO


def test_final_response_is_always_a_person(cfg):
    assert tier(cfg, Action.FINAL_RESPONSE, 0) == Tier.PERSON_ONLY


@pytest.mark.parametrize("direction", [Direction.AGAINST_CUSTOMER, Direction.NEUTRAL])
def test_not_favouring_customer_never_tier_one(cfg, direction):
    assert tier(cfg, Action.BILL_ADJUSTMENT, 100, direction=direction) == Tier.TWO


def test_exception_or_irreversible_is_tier_three(cfg):
    assert tier(cfg, Action.BILL_ADJUSTMENT, 100, exc=True) == Tier.THREE
    assert tier(cfg, Action.BILL_ADJUSTMENT, 100, rev=False) == Tier.THREE


def test_actions_on_a_case_are_summed_so_limits_cannot_be_split(cfg):
    hist = {Action.BILL_ADJUSTMENT: 9000}
    assert tier(cfg, Action.BILL_ADJUSTMENT, 1000, hist=hist) == Tier.ONE      # total 10000
    assert tier(cfg, Action.BILL_ADJUSTMENT, 1001, hist=hist) == Tier.TWO      # total 10001
    assert tier(cfg, Action.BILL_ADJUSTMENT, 100, hist={Action.BILL_ADJUSTMENT: 100000}) == Tier.THREE


def test_history_of_other_categories_is_not_added(cfg):
    assert tier(cfg, Action.BILL_ADJUSTMENT, 10000, hist={Action.GOODWILL_CREDIT: 15000}) == Tier.ONE


def test_category_without_a_limit_defaults_to_tier_three(cfg):
    assert tier(cfg, Action.HOLD, 0) == Tier.THREE
    bare = Config(limits={}, always_person=frozenset())
    assert tier(bare, Action.BILL_ADJUSTMENT, 1) == Tier.THREE


def test_negative_amount_is_refused(cfg):
    with pytest.raises(ValueError):
        tier(cfg, Action.REFUND, -1)


def test_bad_config_is_refused(tmp_path):
    p = tmp_path / "bad.yaml"
    p.write_text("limits:\n  refund: { tier1: 500, tier2: 100 }\n")
    with pytest.raises(ValueError):
        load_config(p)
