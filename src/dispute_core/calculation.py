"""Deterministic calculation helpers (LLD section 9).

The same inputs always give the same figures. No model ever produces a money figure.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from .hashing import sha256_hex, canonical_json
from .money import line_amount_pence, round_pence, to_decimal


@dataclass(frozen=True)
class Line:
    date_from: date
    date_to: date  # inclusive
    kind: str
    units: str
    rate_pence_per_unit: str

    @property
    def days(self) -> int:
        return (self.date_to - self.date_from).days + 1

    @property
    def amount_pence(self) -> int:
        return line_amount_pence(self.units, self.rate_pence_per_unit)


def back_billing_cutoff(bill_date: date, months: int = 12) -> date:
    """Date `months` before the bill date. Charges for days before this are not billable.

    Month-end is clamped, so 2026-03-31 minus 1 month is 2026-02-28.
    """
    if months < 0:
        raise ValueError("months must be non-negative")
    total = bill_date.year * 12 + (bill_date.month - 1) - months
    year, month = divmod(total, 12)
    month += 1
    day = min(bill_date.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


@dataclass(frozen=True)
class BackBilling:
    applied: bool
    cutoff_date: date
    kept_pence: int
    excluded_pence: int
    exception_flag: bool


def apply_back_billing(
    lines: list[Line], bill_date: date, *, months: int = 12, exception_flag: bool = False
) -> BackBilling:
    """Split the lines into billable and excluded amounts around the cutoff.

    A line that straddles the cutoff is pro-rated by day; the excluded part is the line
    amount minus the kept part, so the two always add up to the line amount. With an
    exception flag the rule is not applied and the case must go to a person.
    """
    cutoff = back_billing_cutoff(bill_date, months)
    kept = excluded = 0
    for ln in lines:
        amount = ln.amount_pence
        if exception_flag or ln.date_from >= cutoff:
            kept += amount
        elif ln.date_to < cutoff:
            excluded += amount
        else:
            billable_days = (ln.date_to - cutoff).days + 1
            part = round_pence(Decimal(amount) * billable_days / ln.days)
            kept += part
            excluded += amount - part
    return BackBilling(
        applied=not exception_flag and excluded > 0,
        cutoff_date=cutoff,
        kept_pence=kept,
        excluded_pence=excluded,
        exception_flag=exception_flag,
    )


def split_units_by_day(
    total_units: str | Decimal, period_start: date, period_end: date, split_date: date
) -> tuple[Decimal, Decimal]:
    """Split consumption evenly by day at a date (move-in, move-out or tariff change).

    The first part covers period_start..split_date-1 and the second split_date..period_end.
    The two parts always add up to the total.
    """
    if not (period_start < split_date <= period_end):
        raise ValueError("split_date must fall after period_start and no later than period_end")
    total = to_decimal(total_units)
    days = (period_end - period_start).days + 1
    first_days = (split_date - period_start).days
    first = total * first_days / days
    return first, total - first


def difference_pence(billed_pence: int, correct_pence: int) -> int:
    """Positive means the customer was overcharged (billed more than correct)."""
    return billed_pence - correct_pence


def inputs_hash(inputs: dict) -> str:
    """Hash of the calculation inputs so a calculation can be replayed and compared."""
    return sha256_hex(canonical_json(inputs))


def day_after(d: date) -> date:
    return d + timedelta(days=1)
