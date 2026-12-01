"""Hostile-intent evidence accumulator (patch P4).

Humans do not escalate to anger on the first ambiguous offence: they
accumulate *evidence about intent* first (attribution), and only flip to the
hostile interpretation once enough of it piles up.  This module models that
accumulator; the emotional spike-decay in ``affect.py`` stays a fast variable.

Design (mirrors scripts/sim_affect_channel.py, validated there):

* Evidence decays with a half-life (default 12 turns) and grows by the
  intensity of each ``user_hostility`` event.
* When evidence crosses the threshold, hostility is *confirmed*: unconfirmed
  evidence biases the behaviour pull toward ``probe`` (asking back / checking
  intent), confirmed evidence biases toward ``set_boundary``.
* Confirmation slowly re-trusts after a calm gap when
  ``release_half_life_turns`` is configured; a new hostile event resets it.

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
    release_half_life_turns: float = 0.0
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
            release_half_life_turns=float(cfg.get("release_half_life_turns", 0.0)),
            probe_gain=float(cfg.get("probe_gain", 1.2)),
            boundary_bonus=float(cfg.get("boundary_bonus", 0.5)),
        )
        self.evidence: float = 0.0
        self.confirmed: bool = False
        self.confirmed_strength: float = 0.0

    @property
    def enabled(self) -> bool:
        return self.cfg.enabled

    def reset(self) -> None:
        self.evidence = 0.0
        self.confirmed = False
        self.confirmed_strength = 0.0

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
        if gained > 0 and self.evidence >= self.cfg.threshold:
            self.confirmed = True
            self.confirmed_strength = 1.0
        elif gained == 0 and self.confirmed and self.cfg.release_half_life_turns > 0:
            # Slow re-trust: confirmation fades after a calm gap.  A new
            # hostile event resets it to full strength.
            self.confirmed_strength *= 0.5 ** (max(0.0, float(dt)) / self.cfg.release_half_life_turns)
            if self.confirmed_strength < 0.5:
                self.confirmed = False
                self.confirmed_strength = 0.0
        # Do not re-confirm on a later silent turn: confirmation is only
        # created by fresh hostile evidence.  After a release, the pool may
        # still be above threshold, but it must not re-latch by itself.


    def as_dict(self) -> Dict[str, Any]:
        return {
            "enabled": self.cfg.enabled,
            "evidence": round(self.evidence, 6),
            "confirmed": self.confirmed,
            "confirmed_strength": round(self.confirmed_strength, 6),
            "threshold": self.cfg.threshold,
            "half_life_turns": self.cfg.half_life_turns,
            "release_half_life_turns": self.cfg.release_half_life_turns,
        }

    def restore(self, state: Dict[str, Any] | None) -> None:
        state = state or {}
        self.evidence = float(state.get("evidence", 0.0))
        self.confirmed = bool(state.get("confirmed", False))
        self.confirmed_strength = float(state.get("confirmed_strength", 1.0 if self.confirmed else 0.0))
