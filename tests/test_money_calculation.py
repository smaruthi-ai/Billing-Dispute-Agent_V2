from datetime import date
from decimal import Decimal

import pytest

from dispute_core.calculation import (Line, apply_back_billing, back_billing_cutoff,
                                      difference_pence, inputs_hash, split_units_by_day)
from dispute_core.money import format_gbp, line_amount_pence, round_pence, to_decimal


@pytest.mark.parametrize("units,rate,expected", [
    ("123.4", "28.5", 3517),      # 3516.9 -> 3517
    ("100", "28.5", 2850),
    ("1", "0.5", 1),               # half rounds up
    ("1", "0.49", 0),
    ("3", "0.5", 2),               # 1.5 -> 2
    ("0", "28.5", 0),
    ("10.001", "30.00", 300),      # 300.03 -> 300
])
def test_line_amount_rounds_half_up(units, rate, expected):
    assert line_amount_pence(units, rate) == expected


def test_floats_are_refused():
    with pytest.raises(TypeError):
        to_decimal(0.1)
    with pytest.raises(ValueError):
        to_decimal("not a number")
    with pytest.raises(ValueError):
        to_decimal("NaN")


def test_round_pence_half_up_not_bankers():
    assert round_pence(Decimal("2.5")) == 3
    assert round_pence(Decimal("3.5")) == 4
    assert round_pence(Decimal("0.5")) == 1


@pytest.mark.parametrize("pence,text", [(42000, "420.00"), (5, "0.05"), (0, "0.00"), (100, "1.00"), (-250, "-2.50")])
def test_format_gbp(pence, text):
    assert format_gbp(pence) == text


def test_format_gbp_refuses_non_int():
    with pytest.raises(TypeError):
        format_gbp(1.5)  # type: ignore[arg-type]


@pytest.mark.parametrize("bill,months,cutoff", [
    (date(2026, 3, 31), 12, date(2025, 3, 31)),
    (date(2026, 3, 31), 1, date(2026, 2, 28)),     # month-end clamp
    (date(2024, 3, 31), 1, date(2024, 2, 29)),     # leap year
    (date(2026, 1, 15), 12, date(2025, 1, 15)),
    (date(2026, 1, 15), 13, date(2024, 12, 15)),   # crosses a year boundary
    (date(2024, 2, 29), 12, date(2023, 2, 28)),
])
def test_back_billing_cutoff(bill, months, cutoff):
    assert back_billing_cutoff(bill, months) == cutoff


def L(a, b, units="100", rate="10"):
    return Line(date(*a), date(*b), "energy", units, rate)


def test_back_billing_boundary_day():
    bill = date(2026, 3, 31)  # cutoff 2025-03-31
    inside = L((2025, 3, 31), (2025, 4, 30))      # starts on the cutoff: billable
    outside = L((2025, 3, 1), (2025, 3, 30))      # ends the day before: excluded
    r = apply_back_billing([inside, outside], bill)
    assert r.kept_pence == inside.amount_pence
    assert r.excluded_pence == outside.amount_pence
    assert r.applied is True


def test_back_billing_straddling_line_is_prorated_and_adds_up():
    bill = date(2026, 3, 31)  # cutoff 2025-03-31
    ln = L((2025, 3, 21), (2025, 4, 9), units="200", rate="7.3")  # 20 days, 11 on/after cutoff
    r = apply_back_billing([ln], bill)
    assert r.kept_pence + r.excluded_pence == ln.amount_pence
    assert r.kept_pence == round_pence(Decimal(ln.amount_pence) * 10 / 20)  # 10 billable days


def test_back_billing_nothing_excluded_when_all_recent():
    r = apply_back_billing([L((2026, 1, 1), (2026, 2, 28))], date(2026, 3, 31))
    assert r.excluded_pence == 0 and r.applied is False


def test_back_billing_exception_flag_disables_rule():
    old = L((2024, 1, 1), (2024, 1, 31))
    r = apply_back_billing([old], date(2026, 3, 31), exception_flag=True)
    assert r.excluded_pence == 0 and r.kept_pence == old.amount_pence
    assert r.exception_flag is True and r.applied is False


def test_split_units_by_day_adds_up():
    a, b = split_units_by_day("365", date(2026, 1, 1), date(2026, 12, 31), date(2026, 7, 1))
    assert a == Decimal("181") and a + b == Decimal("365")
    a, b = split_units_by_day("100", date(2026, 1, 1), date(2026, 1, 3), date(2026, 1, 2))
    assert a + b == Decimal("100")


@pytest.mark.parametrize("split", [date(2026, 1, 1), date(2025, 12, 31), date(2026, 2, 1)])
def test_split_units_rejects_bad_split_date(split):
    with pytest.raises(ValueError):
        split_units_by_day("10", date(2026, 1, 1), date(2026, 1, 31), split)


def test_difference_sign_means_overcharge():
    assert difference_pence(12000, 9000) == 3000
    assert difference_pence(9000, 12000) == -3000


def test_inputs_hash_is_stable_and_sensitive():
    a = {"case_id": "X", "period": {"start": "2025-01-01", "end": "2026-03-31"}, "rule_set_version": "2026.1"}
    b = {"rule_set_version": "2026.1", "period": {"end": "2026-03-31", "start": "2025-01-01"}, "case_id": "X"}
    assert inputs_hash(a) == inputs_hash(b)
    assert inputs_hash(a) != inputs_hash({**a, "rule_set_version": "2026.2"})
