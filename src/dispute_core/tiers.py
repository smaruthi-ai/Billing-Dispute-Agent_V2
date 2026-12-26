"""Approval tier determination (LLD section 10.1). Computed by code; the model cannot influence it."""
from __future__ import annotations

from enum import Enum, IntEnum
from typing import Mapping

from .config import Config


class Action(str, Enum):
    BILL_ADJUSTMENT = "bill_adjustment"
    BACK_BILLING_REDUCTION = "back_billing_reduction"
    GOODWILL_CREDIT = "goodwill_credit"
    REFUND = "refund"
    REJECT_DISPUTE = "reject_dispute"
    FINAL_RESPONSE = "final_response"
    HOLD = "hold"


class Direction(str, Enum):
    FAVOURS_CUSTOMER = "favours_customer"
    AGAINST_CUSTOMER = "against_customer"
    NEUTRAL = "neutral"


class Tier(IntEnum):
    ONE = 1  # the agent may act alone
    TWO = 2  # advisor or team leader approves
    THREE = 3  # team leader (or manager) approves
    PERSON_ONLY = 4  # never the agent: a person acts (final response)


def determine_tier(
    *,
    action: Action,
    amount_pence: int,
    direction: Direction,
    has_exception: bool,
    reversible: bool,
    case_history: Mapping[Action, int],
    cfg: Config,
) -> Tier:
    """Return the approval tier.

    `case_history` holds pence already actioned on this case per action category, so a
    case cannot be split into several small actions to stay under a limit.
    """
    if amount_pence < 0:
        raise ValueError("amount_pence must be non-negative")
    if action is Action.FINAL_RESPONSE:
        return Tier.PERSON_ONLY
    if action is Action.REJECT_DISPUTE or action.value in cfg.always_person:
        return Tier.TWO  # a person always decides
    if direction is not Direction.FAVOURS_CUSTOMER:
        return Tier.TWO
    if has_exception or not reversible:
        return Tier.THREE

    band = cfg.limits.get(action.value)
    if band is None:
        return Tier.THREE  # no matching limit: highest tier
    total = case_history.get(action, 0) + amount_pence
    if total <= band.tier1:
        return Tier.ONE
    if band.tier2 is not None and total <= band.tier2:
        return Tier.TWO
    return Tier.THREE
