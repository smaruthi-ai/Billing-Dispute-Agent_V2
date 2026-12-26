"""Approval limits and always-person actions, loaded from versioned YAML (LLD section 14)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Band:
    tier1: int  # pence; at or below this the agent may act alone
    tier2: int | None  # pence; at or below this an advisor may approve; None = no band


@dataclass(frozen=True)
class Config:
    limits: dict[str, Band]
    always_person: frozenset[str] = field(default_factory=frozenset)
    back_billing_months: int = 12


DEFAULT_PATH = Path(__file__).resolve().parents[2] / "config" / "limits.yaml"


def load_config(path: Path | str = DEFAULT_PATH) -> Config:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    limits = {}
    for name, band in raw["limits"].items():
        t1, t2 = band["tier1"], band.get("tier2")
        if not isinstance(t1, int) or t1 < 0 or (t2 is not None and (not isinstance(t2, int) or t2 < t1)):
            raise ValueError(f"invalid limits for {name}: {band}")
        limits[name] = Band(t1, t2)
    return Config(
        limits=limits,
        always_person=frozenset(raw.get("always_person", [])),
        back_billing_months=int(raw.get("back_billing", {}).get("limit_months", 12)),
    )
