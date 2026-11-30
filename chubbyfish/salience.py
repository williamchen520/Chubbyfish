"""Salience admission: decide whether a candidate fact enters memory.

Hard contracts bypass the roll; soft evidence is scored, mapped through a
sigmoid, and sampled once. This is admission, not ACT-R recall — the two must
stay separate.
"""

from __future__ import annotations

import math
import random
from typing import Dict, Optional, Tuple

DEFAULT_WEIGHTS = {
    "explicit_remember": 0.40,
    "repeat_topic": 0.20,
    "affect_intensity": 0.20,
    "preference_or_commit": 0.15,
    "novelty": 0.10,
    "trivial_chat": -0.30,
}


def calc_salience(evidence: Dict, weights: Optional[Dict] = None) -> float:
    w = dict(DEFAULT_WEIGHTS)
    w.update(weights or {})
    score = 0.0
    if evidence.get("explicit_remember"):
        score += float(w["explicit_remember"])
    repeat = max(0, int(evidence.get("repeat_count", 0)))
    score += min(repeat * 0.05, float(w["repeat_topic"]))
    score += max(0.0, min(1.0, float(evidence.get("affect_intensity", 0.0)))) * float(w["affect_intensity"])
    if evidence.get("is_preference_or_commit"):
        score += float(w["preference_or_commit"])
    score += max(0.0, min(1.0, float(evidence.get("novelty", 0.0)))) * float(w["novelty"])
    if evidence.get("is_trivial"):
        score += float(w["trivial_chat"])
    return round(max(0.0, min(1.0, score)), 4)


def probability(salience: float, cfg: Optional[Dict] = None) -> float:
    cfg = cfg or {}
    floor = float(cfg.get("floor", 0.02))
    ceil = float(cfg.get("ceil", 0.98))
    mid = float(cfg.get("mid", 0.5))
    steep = float(cfg.get("steep", 8.0))
    p = 1.0 / (1.0 + math.exp(-steep * (float(salience) - mid)))
    return round(floor + (ceil - floor) * p, 6)


def decide(evidence: Dict, cfg: Dict, rng: random.Random,
           forced_reason: Optional[str] = None) -> Tuple[bool, Dict]:
    cfg = dict(cfg or {})
    salience = calc_salience(evidence, cfg.get("weights"))
    if forced_reason:
        return True, {
            "decision": "STORE",
            "forced": True,
            "forced_reason": forced_reason,
            "salience": salience,
            "probability": 1.0,
            "roll": None,
            "evidence": dict(evidence),
            "weights_version": cfg.get("version", "salience-v1"),
        }
    p = probability(salience, cfg)
    roll = rng.random()
    store = roll < p
    return store, {
        "decision": "STORE" if store else "SKIP",
        "forced": False,
        "salience": salience,
        "probability": p,
        "roll": round(roll, 6),
        "evidence": dict(evidence),
        "weights_version": cfg.get("version", "salience-v1"),
    }
