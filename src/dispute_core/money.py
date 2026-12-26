"""Exact money maths. Amounts are integer pence; units and rates are decimal strings.

Rounding mode is round half up per line (Proposed in LLD 9.2; Finance to confirm).
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation


def to_decimal(value: str | int | Decimal) -> Decimal:
    """Parse a decimal string. Floats are refused so binary rounding can never creep in."""
    if isinstance(value, float):
        raise TypeError("floats are not allowed in money maths; pass a string or Decimal")
    try:
        d = Decimal(value) if not isinstance(value, Decimal) else value
    except InvalidOperation as exc:
        raise ValueError(f"not a decimal number: {value!r}") from exc
    if not d.is_finite():
        raise ValueError(f"not a finite number: {value!r}")
    return d


def round_pence(value: Decimal) -> int:
    """Round a value already expressed in pence to whole pence, half up."""
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def line_amount_pence(units: str | Decimal, rate_pence_per_unit: str | Decimal) -> int:
    """Amount for one line: units x rate (pence per unit), rounded half up to whole pence."""
    return round_pence(to_decimal(units) * to_decimal(rate_pence_per_unit))


def format_gbp(pence: int) -> str:
    """Format whole pence as a pounds string, for example 42000 -> '420.00'."""
    if not isinstance(pence, int) or isinstance(pence, bool):
        raise TypeError("pence must be an int")
    sign = "-" if pence < 0 else ""
    pounds, rem = divmod(abs(pence), 100)
    return f"{sign}{pounds}.{rem:02d}"
