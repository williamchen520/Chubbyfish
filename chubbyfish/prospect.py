"""A small, optional reference-point layer (prospect theory, one term only).

We do **not** implement probability weighting or cumulative prospect theory.
The only borrowed idea is loss aversion around a reference utility:

    u'_b = u_b - λ * max(0, r_b - u_b)

`r_b` defaults to the scenario's base logits (the posture the character would
pick with no trait/state signal), so a utility below the default expectation is
penalised more than an equal gain is rewarded. The block is off by default.
"""

from __future__ import annotations

from typing import Dict, List, Sequence

from .config import Config


def reference_utilities(cfg: Config, scenario: str) -> Dict[str, float]:
    block = cfg.prospect_cfg
    custom = block.get("reference") or {}
    if custom:
        return {name: float(custom.get(name, 0.0)) for name in cfg.behaviors}
    base = cfg.scenario(scenario).get("base_logits", {})
    return {name: float(base.get(name, 0.0)) for name in cfg.behaviors}


def adjust(logits: Sequence[float], reference: Dict[str, float],
           behaviors: Sequence[str], loss_aversion: float) -> List[float]:
    lam = max(0.0, float(loss_aversion))
    out = []
    for value, name in zip(logits, behaviors):
        ref = float(reference.get(name, 0.0))
        out.append(float(value) - lam * max(0.0, ref - float(value)))
    return out
