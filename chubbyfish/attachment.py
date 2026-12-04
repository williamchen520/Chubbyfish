"""DAM attachment model prototype (I-07).

This is a deliberately small, auditable pseudocode implementation of the
dimensional attachment model: avoidance and ambivalence are two independent
dimensions. Insensitive care drives avoidance; unresponsive care drives
ambivalence. There is no cross-coupling term, because the model's point is
that the two dimensions can move independently.

This module is not wired into behavior. It is a modeling probe only.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class AttachmentState:
    avoidance: float = 0.0
    ambivalence: float = 0.0

    def as_dict(self) -> Dict[str, float]:
        return {
            "avoidance": round(float(self.avoidance), 6),
            "ambivalence": round(float(self.ambivalence), 6),
        }


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def update(state: AttachmentState,
           insensitivity: float,
           unresponsiveness: float,
           dt: float = 1.0,
           avoidance_rate: float = 0.2,
           ambivalence_rate: float = 0.2) -> AttachmentState:
    """Leaky integration toward the two independent care dimensions.

    ``insensitivity`` and ``unresponsiveness`` are normalized [0, 1] inputs.
    A sensitive/responsive input is 0 and lets the dimension return toward 0.
    """
    dt = max(0.0, float(dt))
    if dt == 0:
        return state
    avoidance = _clamp(
        state.avoidance + avoidance_rate * dt
        * (_clamp(insensitivity) - state.avoidance)
    )
    ambivalence = _clamp(
        state.ambivalence + ambivalence_rate * dt
        * (_clamp(unresponsiveness) - state.ambivalence)
    )
    return AttachmentState(round(avoidance, 6), round(ambivalence, 6))


def observe(kind: str, dt: float = 1.0,
            state: AttachmentState | None = None) -> AttachmentState:
    """Convenience inputs used by the probe and tests."""
    state = state or AttachmentState()
    inputs = {
        "sensitive": (0.0, 0.0),
        "insensitive": (1.0, 0.0),
        "unresponsive": (0.0, 1.0),
        "both": (1.0, 1.0),
    }
    insensitivity, unresponsiveness = inputs.get(str(kind), (0.0, 0.0))
    return update(state, insensitivity, unresponsiveness, dt=dt)


def classify(state: AttachmentState,
             threshold: float = 0.6) -> str:
    high_avoidance = state.avoidance >= threshold
    high_ambivalence = state.ambivalence >= threshold
    if high_avoidance and high_ambivalence:
        return "disorganized"
    if high_avoidance:
        return "avoidant"
    if high_ambivalence:
        return "ambivalent"
    return "secure"
