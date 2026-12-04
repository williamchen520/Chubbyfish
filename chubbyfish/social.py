"""Per-person social state (SL-01/SL-03/SL-04).

Deliberately separate from ``goal.relationship`` (a per-turn intent weight),
``person.relationship`` (a human-readable label), and the session-level
``adaptive`` trust/rapport pair. This state is slow, keyed by person_id, and is
not written into the memory evidence chain.

The trust representation is a subjective-logic opinion:

    belief + disbelief + uncertainty = 1

Storage keeps all three; readout projects a scalar with the base rate.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


def _normalize_opinion(belief: float, disbelief: float, uncertainty: float) -> tuple[float, float, float]:
    belief = max(0.0, float(belief))
    disbelief = max(0.0, float(disbelief))
    uncertainty = max(0.0, float(uncertainty))
    total = belief + disbelief + uncertainty
    if total <= 1e-9:
        return 0.0, 0.0, 1.0
    return belief / total, disbelief / total, uncertainty / total


@dataclass(frozen=True)
class SocialState:
    person_id: str
    warmth: float = 0.0
    belief: float = 0.0
    disbelief: float = 0.0
    uncertainty: float = 1.0
    base_rate: float = 0.5
    avoidance: float = 0.0
    ambivalence: float = 0.0
    n_events: int = 0
    updated_at: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {
            "person_id": self.person_id,
            "warmth": round(float(self.warmth), 6),
            "trust": {
                "belief": round(float(self.belief), 6),
                "disbelief": round(float(self.disbelief), 6),
                "uncertainty": round(float(self.uncertainty), 6),
                "base_rate": round(float(self.base_rate), 6),
            },
            "avoidance": round(float(self.avoidance), 6),
            "ambivalence": round(float(self.ambivalence), 6),
            "n_events": int(self.n_events),
            "updated_at": self.updated_at,
        }

    @property
    def trust(self) -> float:
        return round(float(self.belief) + float(self.base_rate) * float(self.uncertainty), 6)


def empty(person_id: str) -> SocialState:
    return SocialState(person_id=str(person_id), updated_at=_now())


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def from_dict(data: Dict[str, Any], person_id: str = "") -> SocialState:
    data = data or {}
    trust = data.get("trust") if isinstance(data.get("trust"), dict) else {}
    b, d, u = _normalize_opinion(
        trust.get("belief", data.get("belief", 0.0)),
        trust.get("disbelief", data.get("disbelief", 0.0)),
        trust.get("uncertainty", data.get("uncertainty", 1.0)),
    )
    return SocialState(
        person_id=str(data.get("person_id") or person_id),
        warmth=_clamp(data.get("warmth", 0.0), -1.0, 1.0),
        belief=b, disbelief=d, uncertainty=u,
        base_rate=_clamp(trust.get("base_rate", data.get("base_rate", 0.5)), 0.0, 1.0),
        avoidance=_clamp(data.get("avoidance", 0.0), 0.0, 1.0),
        ambivalence=_clamp(data.get("ambivalence", 0.0), 0.0, 1.0),
        n_events=max(0, int(data.get("n_events", 0))),
        updated_at=str(data.get("updated_at") or ""),
    )


def observe(state: SocialState, satisfaction: float,
            weight: float = 1.0, warmth_gain: float = 0.02) -> SocialState:
    """Consume one interaction's satisfaction in [0, 1].

    Weight controls how much this event can shrink uncertainty. It is bounded
    to [0, 1] so a single event cannot make the state omniscient.
    """
    s = _clamp(satisfaction, 0.0, 1.0)
    w = _clamp(weight, 0.0, 1.0)
    if w <= 0:
        return state
    b = state.belief + w * s
    d = state.disbelief + w * (1.0 - s)
    u = max(0.0, state.uncertainty - w)
    b, d, u = _normalize_opinion(b, d, u)
    warmth = _clamp(state.warmth + w * (2.0 * s - 1.0) * warmth_gain, -1.0, 1.0)
    return SocialState(
        person_id=state.person_id,
        warmth=round(warmth, 6),
        belief=round(b, 6), disbelief=round(d, 6), uncertainty=round(u, 6),
        base_rate=state.base_rate,
        avoidance=state.avoidance,
        ambivalence=state.ambivalence,
        n_events=state.n_events + 1,
        updated_at=_now(),
    )


def with_warmth(state: SocialState, warmth: float) -> SocialState:
    return SocialState(
        person_id=state.person_id,
        warmth=_clamp(warmth, -1.0, 1.0),
        belief=state.belief, disbelief=state.disbelief,
        uncertainty=state.uncertainty, base_rate=state.base_rate,
        avoidance=state.avoidance, ambivalence=state.ambivalence,
        n_events=state.n_events, updated_at=_now(),
    )


@dataclass(frozen=True)
class Complement:
    angle_deg: float
    dominance: float
    affiliation: float
    sigma_deg: float


def complement(dominance: float, affiliation: float,
               agreeableness: float = 0.5,
               sigma_deg: float = 17.0,
               rng: random.Random | None = None) -> Complement:
    """Interpersonal complement, expression-only.

    ``theta' = -theta + noise`` mirrors dominance while keeping affiliation.
    Dominance is complemented slightly more strongly than affiliation; the
    noise is a primary term, not decoration (Sadler & Woody found the real
    effect is weaker than the textbook rule).
    """
    d = _clamp(dominance, -1.0, 1.0)
    a = _clamp(affiliation, -1.0, 1.0)
    theta = math.atan2(d, a)
    sigma = max(5.0, float(sigma_deg) - 4.0 * (float(agreeableness) - 0.5))
    noise = math.radians(rng.gauss(0.0, sigma) if rng is not None else 0.0)
    target = -theta + noise
    target_d = _clamp(math.sin(target) * 0.85, -1.0, 1.0)
    target_a = _clamp(math.cos(target) * 0.95, -1.0, 1.0)
    angle = math.degrees(target)
    if angle <= -180.0:
        angle += 360.0
    if angle > 180.0:
        angle -= 360.0
    return Complement(round(angle, 4), round(target_d, 6),
                      round(target_a, 6), round(sigma, 4))


def summary(state: SocialState) -> Dict[str, Any]:
    return {
        "person_id": state.person_id,
        "warmth": round(state.warmth, 4),
        "trust": state.trust,
        "uncertainty": round(state.uncertainty, 4),
        "n_events": state.n_events,
    }
