from __future__ import annotations

from dataclasses import dataclass

from .errors import UnsupportedPlanError


@dataclass(frozen=True)
class Plan:
    name: str
    retention_days: int

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "retention_days": self.retention_days,
        }


PLANS = {
    "free": Plan("free", 7),
    "team": Plan("team", 30),
    "enterprise": Plan("enterprise", 90),
}


def plan_for(name: str) -> Plan:
    plan = PLANS.get(name.strip().lower())
    if plan is None:
        raise UnsupportedPlanError(f"unknown plan {name!r}")
    return plan


__all__ = ["PLANS", "Plan", "plan_for"]
