"""Read-only account facts (billing, metering, CRM). Synthetic data stands in for the real systems."""
from __future__ import annotations

from typing import Protocol

# Synthetic customers. Rates are pence per unit as decimal strings; there are no floats anywhere.
SYNTHETIC_ACCOUNTS: dict[str, dict] = {
    "CUST-1001": {  # estimated read: billed on an estimate, the smart-meter read is lower
        "name": "Alex Morgan", "vulnerable": False,
        "estimated_read": {"bill_ref": "INV-77120", "bill_date": "2026-12-01",
                           "period_start": "2026-09-01", "period_end": "2026-11-30",
                           "billed_units": "1250", "actual_units": "980", "unit_rate": "27.5"},
    },
    "CUST-1002": {  # large estimated-read difference: goes to a team leader
        "name": "Sam Patel", "vulnerable": False,
        "estimated_read": {"bill_ref": "INV-77200", "bill_date": "2026-12-01",
                           "period_start": "2026-06-01", "period_end": "2026-11-30",
                           "billed_units": "9800", "actual_units": "4100", "unit_rate": "27.5"},
    },
    "CUST-1003": {  # on the priority services register
        "name": "Jo Ellis", "vulnerable": True,
        "estimated_read": {"bill_ref": "INV-77310", "bill_date": "2026-12-01",
                           "period_start": "2026-09-01", "period_end": "2026-11-30",
                           "billed_units": "1250", "actual_units": "980", "unit_rate": "27.5"},
    },
    "CUST-1004": {  # back-billing: part of the catch-up bill is older than 12 months
        "name": "Chris Doyle", "vulnerable": False,
        "back_billing": {"bill_ref": "INV-77400", "bill_date": "2026-12-01", "exception_flag": False,
                         "lines": [{"date_from": "2025-06-01", "date_to": "2025-11-30", "kind": "electricity",
                                    "units": "1800", "rate": "27.5"},
                                   {"date_from": "2025-12-01", "date_to": "2026-05-31", "kind": "electricity",
                                    "units": "1500", "rate": "27.5"}]},
    },
    "CUST-1005": {  # the evidence does not support the dispute: the bill was correct
        "name": "Pat Quinn", "vulnerable": False,
        "estimated_read": {"bill_ref": "INV-77500", "bill_date": "2026-12-01",
                           "period_start": "2026-09-01", "period_end": "2026-11-30",
                           "billed_units": "980", "actual_units": "980", "unit_rate": "27.5"},
    },
}


class AccountSource(Protocol):
    def get_account(self, customer_ref: str) -> dict | None: ...


class SyntheticSource:
    def __init__(self, accounts: dict[str, dict] | None = None):
        self._a = SYNTHETIC_ACCOUNTS if accounts is None else accounts

    def get_account(self, customer_ref: str) -> dict | None:
        return self._a.get(customer_ref)
