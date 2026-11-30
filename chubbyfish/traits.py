"""Trait baseline: hard bounds + optional, imperceptibly slow drift.

The trait vector is the slow variable.  It is clamped to per-dimension hard
bounds on every write, and the optional drift is rate-limited to ``max_step``
per update so a single experience can never re-shape the character.
"""

from __future__ import annotations

from typing import Dict, Mapping, Optional, Tuple

from .types import TRAITS


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


class TraitModel:
    def __init__(self, cfg: Dict) -> None:
        self.initial_values = {k: float(v) for k, v in cfg["traits"].items()}
        raw_bounds = cfg.get("bounds", {})
        self.bounds: Dict[str, Tuple[float, float]] = {
            k: (float(v[0]), float(v[1])) for k, v in raw_bounds.items()
        }
        self.drift_cfg = cfg.get("drift", {"enabled": False})
        self._values = self.clamp(self.initial_values)

    # -- state -----------------------------------------------------------
    @property
    def values(self) -> Dict[str, float]:
        return dict(self._values)

    def reset(self) -> None:
        self._values = self.clamp(self.initial_values)

    def clamp(self, values: Mapping[str, float]) -> Dict[str, float]:
        out: Dict[str, float] = {}
        for trait in TRAITS:
            if trait not in values:
                raise KeyError(f"missing trait {trait!r}")
            lo, hi = self.bounds.get(trait, (0.0, 1.0))
            out[trait] = round(_clamp(float(values[trait]), lo, hi), 6)
        return out

    def update(self, values: Mapping[str, float]) -> Dict[str, float]:
        self._values = self.clamp(values)
        return self.values

    # -- slow drift ------------------------------------------------------
    @property
    def drift_enabled(self) -> bool:
        return bool(self.drift_cfg.get("enabled", False))

    def drift(self) -> Dict[str, float]:
        """One rate-limited step toward the configured drift target."""
        if not self.drift_enabled:
            return self.values
        rate = float(self.drift_cfg.get("rate", 0.05))
        max_step = float(self.drift_cfg.get("max_step", 0.01))
        if max_step > 0.01 + 1e-9:
            raise ValueError("drift.max_step must stay <= 0.01 (below human notice)")
        target = self.drift_cfg.get("target") or self.initial_values
        moved: Dict[str, float] = {}
        for trait, current in self._values.items():
            goal = float(target.get(trait, current))
            delta = (goal - current) * rate
            delta = _clamp(delta, -max_step, max_step)
            moved[trait] = current + delta
        self._values = self.clamp(moved)
        return self.values


def suggest_bounds(values: Mapping[str, float], slack: float = 0.12) -> Dict[str, Tuple[float, float]]:
    """Utility used by the config generator: bounds around a nominated baseline."""
    out: Dict[str, Tuple[float, float]] = {}
    for trait in TRAITS:
        v = float(values[trait])
        out[trait] = (round(max(0.0, v - slack), 3), round(min(1.0, v + slack), 3))
    return out


def dominant(values: Mapping[str, float]) -> Tuple[str, float]:
    trait = max(TRAITS, key=lambda k: float(values[k]))
    return trait, float(values[trait])
