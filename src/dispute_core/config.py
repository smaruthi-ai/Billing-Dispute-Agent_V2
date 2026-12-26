"""Approval limits and always-person actions, loaded from versioned YAML (LLD section 14)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Band:
    tier1: int  # pence; at or below this the agent may act alone
    tier2: int | None  # pence; at or below this a team leader approves; None = no tier-2 band
    tier2_unlimited: bool = False  # tier 2 has no upper cap (refunds over the tier-1 limit)


@dataclass(frozen=True)
class Config:
    limits: dict[str, Band]
    always_person: frozenset[str] = field(default_factory=frozenset)
    back_billing_months: int = 12
    auto_action_enabled: bool = False  # on only in the limited-auto phase
    auto_action_dispute_types: frozenset[str] = field(default_factory=frozenset)


DEFAULT_PATH = Path(__file__).resolve().parents[2] / "config" / "limits.yaml"


def load_config(path: Path | str = DEFAULT_PATH) -> Config:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    limits = {}
    for name, band in raw["limits"].items():
        t1, t2 = band["tier1"], band.get("tier2")
        unlimited = t2 == "unlimited"
        if unlimited:
            t2 = None
        if not isinstance(t1, int) or t1 < 0 or (t2 is not None and (not isinstance(t2, int) or t2 < t1)):
            raise ValueError(f"invalid limits for {name}: {band}")
        limits[name] = Band(t1, t2, unlimited)
    return Config(
        limits=limits,
        always_person=frozenset(raw.get("always_person", [])),
        back_billing_months=int(raw.get("back_billing", {}).get("limit_months", 12)),
        auto_action_enabled=bool(raw.get("auto_action", {}).get("enabled", False)),
        auto_action_dispute_types=frozenset(raw.get("auto_action", {}).get("dispute_types", [])),
    )
