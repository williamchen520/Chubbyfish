"""Observation-only soft mode posterior.

The hard mode machine still decides. This module answers "how sure is the
system about that mode?" by scoring the four modes from current states and
softmaxing them.

    p(mode) = softmax(score(mode) / temperature)

It never changes sampling; it only adds `mode_probs / confidence / entropy`
to the audit.
"""

from __future__ import annotations

import math
from typing import Dict, List

DEFAULT_WEIGHTS = {
    "defensive": {"safety": 2.5, "trust": 1.0},
    "withdrawn": {"fatigue": 2.0, "engagement": 1.2, "rapport": 0.8},
    "warm": {"rapport": 1.5, "trust": 0.8, "engagement": 0.6},
    "normal": {},
}


def _softmax(scores: Dict[str, float], temperature: float) -> Dict[str, float]:
    t = max(1e-3, float(temperature))
    values = {k: v / t for k, v in scores.items()}
    peak = max(values.values())
    exps = {k: math.exp(v - peak) for k, v in values.items()}
    total = sum(exps.values()) or 1.0
    return {k: round(v / total, 4) for k, v in exps.items()}


def analyze(states: Dict[str, float], hard_mode: str, cfg: Dict | None = None) -> Dict:
    cfg = dict(cfg or {})
    if not cfg.get("enabled", True) or not states:
        return {}
    temperature = float(cfg.get("temperature", 0.25))
    safety = float(states.get("safety", 0.5))
    trust = float(states.get("trust", 0.5))
    rapport = float(states.get("rapport", 0.0))
    fatigue = float(states.get("fatigue", 0.2))
    engagement = float(states.get("engagement", 0.6))
    scores = {
        "normal": 0.4,
        "defensive": 2.5 * (1.0 - safety) + 1.0 * (1.0 - trust),
        "withdrawn": 2.0 * fatigue + 1.2 * (1.0 - engagement) + 0.8 * (1.0 - rapport),
        "warm": 1.5 * rapport + 0.8 * trust + 0.6 * engagement,
    }
    probs = _softmax(scores, temperature)
    ordered: List[Dict] = sorted(
        ({"mode": k, "p": v} for k, v in probs.items()), key=lambda item: item["p"], reverse=True
    )
    entropy = -sum(v * math.log(v + 1e-12) for v in probs.values()) / math.log(len(probs))
    state_uncertainty = {
        k: round(4.0 * float(v) * (1.0 - float(v)), 4) for k, v in states.items()
    }
    return {
        "mode_hard": hard_mode,
        "mode_probs": probs,
        "top_mode": ordered[0]["mode"],
        "confidence": ordered[0]["p"],
        "entropy": round(entropy, 4),
        "hard_vs_soft": round(1.0 - float(probs.get(hard_mode, 0.0)), 4),
        "state_uncertainty": state_uncertainty,
        "state_uncertainty_mean": round(sum(state_uncertainty.values()) / max(1, len(state_uncertainty)), 4),
    }
