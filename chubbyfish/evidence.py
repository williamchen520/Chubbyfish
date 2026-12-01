"""Hostile-intent evidence accumulator (patch P4).

Humans do not escalate to anger on the first ambiguous offence: they
accumulate *evidence about intent* first (attribution), and only flip to the
hostile interpretation once enough of it piles up.  This module models that
accumulator; the emotional spike-decay in ``affect.py`` stays a fast variable.

Design (mirrors scripts/sim_affect_channel.py, validated there):

* Evidence decays with a half-life (default 12 turns) and grows by the
  intensity of each ``user_hostility`` event.
* When evidence crosses the threshold, hostility is *confirmed* for the rest
  of the session (a latch): unconfirmed evidence biases the behaviour pull
  toward ``probe`` (asking back / checking intent), confirmed evidence biases
  toward ``set_boundary``.

The accumulator is deliberately separate from appraisal so it can be audited
and toggled independently.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Sequence

from .types import EmotionEvent


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


@dataclass(frozen=True)
class EvidenceConfig:
    enabled: bool = False
    threshold: float = 1.6
    half_life_turns: float = 12.0
    probe_gain: float = 1.2
    boundary_bonus: float = 0.5


class HostileEvidence:
    """Session-scoped evidence pool with a confirmation latch."""

    def __init__(self, cfg: Dict[str, Any] | None = None) -> None:
        cfg = cfg or {}
        self.cfg = EvidenceConfig(
            enabled=bool(cfg.get("enabled", False)),
            threshold=float(cfg.get("threshold", 1.6)),
            half_life_turns=float(cfg.get("half_life_turns", 12.0)),
            probe_gain=float(cfg.get("probe_gain", 1.2)),
            boundary_bonus=float(cfg.get("boundary_bonus", 0.5)),
        )
        self.evidence: float = 0.0
        self.confirmed: bool = False

    @property
    def enabled(self) -> bool:
        return self.cfg.enabled

    def reset(self) -> None:
        self.evidence = 0.0
        self.confirmed = False

    def update(self, events: Sequence[EmotionEvent], dt: float = 1.0) -> None:
        """Decay the pool, add this step's hostile evidence, maybe confirm."""
        if not self.cfg.enabled or self.cfg.half_life_turns <= 0:
            return
        self.evidence *= 0.5 ** (max(0.0, float(dt)) / self.cfg.half_life_turns)
        gained = sum(
            _clamp01(float(e.intensity))
            for e in events
            if getattr(e, "type", None) == "user_hostility"
        )
        self.evidence += gained
        if self.evidence >= self.cfg.threshold:
            # Latch: once hostility is confirmed it stays confirmed for the
            # session.  Re-trusting is the relationship layer's job, not the
            # fast evidence channel's.
            self.confirmed = True

    def as_dict(self) -> Dict[str, Any]:
        return {
            "enabled": self.cfg.enabled,
            "evidence": round(self.evidence, 6),
            "confirmed": self.confirmed,
            "threshold": self.cfg.threshold,
            "half_life_turns": self.cfg.half_life_turns,
        }

    def restore(self, state: Dict[str, Any] | None) -> None:
        state = state or {}
        self.evidence = float(state.get("evidence", 0.0))
        self.confirmed = bool(state.get("confirmed", False))
