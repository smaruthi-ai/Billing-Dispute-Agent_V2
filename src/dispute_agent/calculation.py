"""Deterministic dispute calculations. The model never produces a money figure; these functions do."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from dispute_core.calculation import Line, apply_back_billing, inputs_hash
from dispute_core.money import line_amount_pence
from dispute_core.tiers import Action


@dataclass(frozen=True)
class CalcResult:
    dispute_type: str
    action: Action
    amount_pence: int  # 0 means the evidence does not support an adjustment
    billed_pence: int
    calc_ref: str
    inputs: dict
    has_exception: bool = False
    explanation: str = ""


def _ref(kind: str, inputs: dict) -> str:
    return f"CALC-{kind}-{inputs_hash(inputs)[:12]}"


def estimated_read(f: dict) -> CalcResult:
    inputs = {k: f[k] for k in ("bill_ref", "period_start", "period_end", "billed_units", "actual_units", "unit_rate")}
    billed = line_amount_pence(f["billed_units"], f["unit_rate"])
    correct = line_amount_pence(f["actual_units"], f["unit_rate"])
    diff = max(billed - correct, 0)
    return CalcResult("estimated_read", Action.BILL_ADJUSTMENT, diff, billed, _ref("ER", inputs), inputs,
                      explanation=f"Billed {f['billed_units']} units, actual {f['actual_units']} units at {f['unit_rate']}p")


def back_billing(f: dict) -> CalcResult:
    lines = [Line(date.fromisoformat(x["date_from"]), date.fromisoformat(x["date_to"]), x["kind"], x["units"], x["rate"])
             for x in f["lines"]]
    bb = apply_back_billing(lines, date.fromisoformat(f["bill_date"]), exception_flag=bool(f["exception_flag"]))
    inputs = {"bill_ref": f["bill_ref"], "bill_date": f["bill_date"], "exception_flag": bool(f["exception_flag"]), "lines": f["lines"]}
    billed = sum(ln.amount_pence for ln in lines)
    return CalcResult("back_billing", Action.BACK_BILLING_REDUCTION, bb.excluded_pence, billed, _ref("BB", inputs), inputs,
                      has_exception=bb.exception_flag,
                      explanation=f"Charges before {bb.cutoff_date.isoformat()} cannot be billed")


CALCULATORS = {"estimated_read": estimated_read, "back_billing": back_billing}
