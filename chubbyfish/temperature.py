"""Observation-only temperature schedule.

The sampled distribution still uses `sampling.temperature`; this module only
computes what a state-aware temperature *would* be, so we can inspect it in the
audit before changing behaviour.

    base * (1 - fatigue_gain*fatigue - safety_gain*(1-safety) + engagement_gain*engagement)
"""

from __future__ import annotations

from typing import Dict


def suggest_temperature(base: float, states: Dict[str, float], cfg,
                        entropy: float = 0.0) -> float:
    block = cfg.temperature_schedule_cfg
    if not block.get("enabled", True):
        return round(float(base), 6)
    fatigue = float(states.get("fatigue", 0.2))
    safety = float(states.get("safety", 0.7))
    engagement = float(states.get("engagement", 0.6))
    value = float(base) * (
        1.0
        - float(block.get("fatigue_gain", 0.25)) * fatigue
        - float(block.get("safety_gain", 0.2)) * (1.0 - safety)
        + float(block.get("engagement_gain", 0.1)) * engagement
    )
    entropy = max(0.0, min(1.0, float(entropy)))
    value *= 1.0 - float(block.get("uncertainty_gain", 0.2)) * entropy
    low = float(block.get("min", 0.6))
    high = float(block.get("max", 1.4))
    return round(max(low, min(high, value)), 6)
