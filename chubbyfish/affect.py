"""Circumplex affect layer: a fast, decaying, two-dimensional disturbance.

Design decisions (deliberate, and testable):

* Affect is a *separate fast variable*.  It never writes back into the trait
  vector; it only contributes to the behaviour logits and to the style
  modifiers handed to the LLM.
* Each event is an impulse.  Between events the state relaxes exponentially to
  the reference point, which is the standard first-order / half-life decay used
  by ALMA, FAtiMA, GAMYGDALA and DECADE.
* ``attack_gain`` < 1 models rise time: a single strong event does not jump to
  its peak instantly, so the "上升速度" parameter is explicit and auditable.

Confidence note: this is a *statistical simulation* of observable behaviour,
not a model of felt emotion.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Iterable, List, Sequence, Tuple


@dataclass(frozen=True)
class AffectState:
    valence: float
    arousal: float
    t: float = 0.0
    # Slow reference point (mood residue / sulk).  ``None`` means "use the
    # configured static reference" so serialised states from older versions
    # and hand-constructed states keep working unchanged.
    ref_valence: float | None = None
    ref_arousal: float | None = None
    # Slow mood layer; independent of the fast affect readout.
    mood_valence: float = 0.0
    mood_arousal: float = 0.0

    def as_dict(self) -> Dict[str, float]:
        out = {"valence": round(self.valence, 6), "arousal": round(self.arousal, 6), "t": self.t,
               "mood_valence": round(self.mood_valence, 6),
               "mood_arousal": round(self.mood_arousal, 6)}
        if self.ref_valence is not None:
            out["ref_valence"] = round(self.ref_valence, 6)
        if self.ref_arousal is not None:
            out["ref_arousal"] = round(self.ref_arousal, 6)
        return out


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _soft_clamp(x: float, lo: float, hi: float, margin: float = 0.0) -> float:
    """Compress values near the bounds instead of pinning them exactly there."""
    if margin <= 0 or hi <= lo:
        return _clamp(x, lo, hi)
    margin = min(margin, (hi - lo) / 2.0)
    if x < lo:
        return lo
    if x > hi:
        return hi
    if x < lo + margin:
        return lo + margin * (1.0 - math.exp(-(x - lo) / margin))
    if x > hi - margin:
        return hi - margin * (1.0 - math.exp(-(hi - x) / margin))
    return x


class AffectModel:
    """Two-dimensional (valence, arousal) affect with pulse + exponential decay."""

    def __init__(self, cfg: Dict) -> None:
        self.cfg = cfg
        self.ref = cfg["reference"]
        self.half_life = cfg["half_life_turns"]
        self.gain = cfg["attack_gain"]
        self.max_delta = cfg["max_abs_delta"]
        self.bounds = cfg.get(
            "bounds", {"valence": [-1.0, 1.0], "arousal": [0.0, 1.0]}
        )
        # Slow reference drift (mood residue): the reference point itself
        # follows the observed valence at a small per-turn rate, so strong
        # affective episodes leave a slowly-decaying trace on the baseline.
        # Off by default; enable via ``affect.residue`` in the codemap.
        residue = cfg.get("residue", {})
        self.residue_enabled = bool(residue.get("enabled", False))
        self.residue_rate = float(residue.get("rate", 0.01))
        self.residue_max_shift = float(residue.get("max_shift", 0.30))
        self.circadian_enabled = bool(cfg.get("circadian", {}).get("enabled", False))
        self.circadian_peak_hour = float(cfg.get("circadian", {}).get("peak_hour", 17.0))
        self.circadian_amplitude = float(cfg.get("circadian", {}).get("amplitude", 0.06))
        noise = cfg.get("noise") or {}
        self.noise_enabled = bool(noise.get("enabled", False))
        self.noise_sigma_valence = float(noise.get("sigma_valence", 0.02))
        self.noise_sigma_arousal = float(noise.get("sigma_arousal", 0.015))
        self.noise_seed = int(noise.get("seed", 0))
        self.rng = random.Random(self.noise_seed)
        self.soft_margin = float(cfg.get("soft_margin", 0.0))
        mood = cfg.get("mood") or {}
        self.mood_enabled = bool(mood.get("enabled", False))
        self.mood_half_life = max(1.0, float(mood.get("half_life_minutes", 360.0)))
        self.mood_gain = max(0.0, min(1.0, float(mood.get("gain", 0.3))))
        self.mood_readout = bool(mood.get("readout", True))

    # -- state -----------------------------------------------------------
    def initial(self) -> AffectState:
        if self.residue_enabled:
            return AffectState(
                float(self.ref["valence"]),
                float(self.ref["arousal"]),
                0.0,
                ref_valence=float(self.ref["valence"]),
                ref_arousal=float(self.ref["arousal"]),
            )
        return AffectState(float(self.ref["valence"]), float(self.ref["arousal"]), 0.0)

    @staticmethod
    def _local_hour(local_hour: float | None) -> float:
        if local_hour is not None:
            return float(local_hour) % 24.0
        now = datetime.now().astimezone()
        return now.hour + now.minute / 60.0 + now.second / 3600.0

    def circadian_offset(self, local_hour: float | None = None) -> float:
        if not self.circadian_enabled:
            return 0.0
        hour = self._local_hour(local_hour)
        phase = 2.0 * math.pi * (hour - self.circadian_peak_hour) / 24.0
        return self.circadian_amplitude * math.cos(phase)

    def tag(self, state: AffectState) -> Dict[str, float]:
        """Encode the current deviation for a memory's affect_tag."""
        ref_v = (
            float(state.ref_valence)
            if state.ref_valence is not None
            else float(self.ref["valence"])
        )
        return {
            "v": round(_clamp(state.valence - ref_v, -1.0, 1.0), 6),
            "a": round(_clamp(state.arousal - float(self.ref["arousal"]), -1.0, 1.0), 6),
        }

    def decay_factor(self, dimension: str, dt: float) -> float:
        half = float(self.half_life[dimension])
        if half <= 0:
            raise ValueError("half_life_turns must be > 0")
        return 0.5 ** (max(0.0, float(dt)) / half)

    # -- dynamics --------------------------------------------------------
    def advance(
        self,
        state: AffectState,
        impulses: Sequence[Tuple[float, float]],
        dt: float = 1.0,
        local_hour: float | None = None,
    ) -> AffectState:
        """Relax toward the (possibly drifting) reference, apply impulses."""
        t = state.t + max(0.0, dt)
        v_ref0, a_ref = float(self.ref["valence"]), float(self.ref["arousal"])

        if self.residue_enabled:
            base_v_ref = float(state.ref_valence) if state.ref_valence is not None else v_ref0
        else:
            base_v_ref = v_ref0
        v_ref = _clamp(
            base_v_ref + self.circadian_offset(local_hour),
            *self.bounds["valence"],
        )

        v = v_ref + (state.valence - v_ref) * self.decay_factor("valence", dt)
        a = a_ref + (state.arousal - a_ref) * self.decay_factor("arousal", dt)

        dv_event = sum(float(x[0]) for x in impulses) * float(self.gain["valence"])
        da_event = sum(float(x[1]) for x in impulses) * float(self.gain["arousal"])
        dv = dv_event
        da = da_event
        if self.noise_enabled and dt > 0:
            scale = math.sqrt(min(1.0, max(0.0, float(dt))))
            dv += self.rng.gauss(0.0, self.noise_sigma_valence) * scale
            da += self.rng.gauss(0.0, self.noise_sigma_arousal) * scale
        v += dv
        a += da

        # Clamp to the drift window around the *current* reference first, then
        # to the absolute bounds -- both must apply, otherwise a sunken
        # reference would let valence escape [-1, 1].
        v = _clamp(v, v_ref - self.max_delta["valence"], v_ref + self.max_delta["valence"])
        a = _clamp(a, a_ref - self.max_delta["arousal"], a_ref + self.max_delta["arousal"])
        v = _soft_clamp(v, *self.bounds["valence"], margin=self.soft_margin)
        a = _soft_clamp(a, *self.bounds["arousal"], margin=self.soft_margin)
        mood_v = float(state.mood_valence)
        mood_a = float(state.mood_arousal)
        if self.mood_enabled and dt > 0:
            decay = 0.5 ** (max(0.0, float(dt)) / self.mood_half_life)
            mood_v = _clamp(mood_v * decay + dv_event * self.mood_gain, -1.0, 1.0)
            mood_a = _clamp(mood_a * decay + da_event * self.mood_gain, -1.0, 1.0)

        if self.residue_enabled:
            new_v_ref = base_v_ref + (v - v_ref) * self.residue_rate * max(0.0, float(dt))
            new_v_ref = _clamp(
                new_v_ref,
                v_ref0 - self.residue_max_shift,
                v_ref0 + self.residue_max_shift,
            )
            return AffectState(
                round(v, 6), round(a, 6), round(t, 6),
                ref_valence=round(new_v_ref, 6), ref_arousal=a_ref,
                mood_valence=round(mood_v, 6), mood_arousal=round(mood_a, 6),
            )
        return AffectState(round(v, 6), round(a, 6), round(t, 6),
                           mood_valence=round(mood_v, 6),
                           mood_arousal=round(mood_a, 6))

    def apply_events(
        self,
        state: AffectState,
        resolved: Iterable[Tuple[float, float, float]],
        dt: float = 1.0,
        local_hour: float | None = None,
    ) -> AffectState:
        """``resolved`` is an iterable of (valence_delta, arousal_delta, intensity)."""
        impulses = [(dv * k, da * k) for dv, da, k in resolved]
        return self.advance(state, impulses, dt, local_hour=local_hour)

    # -- read-outs -------------------------------------------------------
    def _arousal_dev(self, state: AffectState) -> float:
        a_ref = float(self.ref["arousal"])
        span = (1.0 - a_ref) if state.arousal >= a_ref else max(1e-6, a_ref)
        return (state.arousal - a_ref) / span

    def _readout(self, state: AffectState) -> Tuple[float, float]:
        if self.mood_enabled and self.mood_readout:
            return (_clamp(state.valence + state.mood_valence, -1.0, 1.0),
                    _clamp(state.arousal + state.mood_arousal, 0.0, 1.0))
        return state.valence, state.arousal

    def features(self, state: AffectState, names: Sequence[str]) -> List[float]:
        v, a = self._readout(state)
        derived = {
            "valence": v,
            "arousal": a,
            "arousal_dev": self._arousal_dev(state),
            "tension": max(0.0, -v) * max(0.0, a - 0.5) * 2.0,
            "positivity": max(0.0, v),
        }
        return [float(derived[name]) for name in names]

    def style_modifiers(self, state: AffectState) -> Dict[str, float]:
        """Coefficients in [0.5, 1.8] consumed by the LLM realisation prompt.

        They shape *delivery* only (warmth, verbosity, directness, energy,
        caution); they never change the sampled behaviour or the trait vector.
        The coefficients themselves are externalised in ``affect.style``.
        """
        v, a = self._readout(state)
        terms = {
            "valence": v,
            "arousal_dev": self._arousal_dev(state),
            "neg_valence": max(0.0, -v),
            "pos_valence": max(0.0, v),
            "hyper_arousal": max(0.0, a - 0.60),
            "abs_valence": abs(v),
        }
        spec = self.cfg.get("style")
        if spec:
            out: Dict[str, float] = {}
            for name, item in spec.items():
                value = float(item.get("base", 1.0))
                for term, weight in item.get("terms", {}).items():
                    if term not in terms:
                        raise ValueError(f"unknown style term {term!r}")
                    value += float(weight) * terms[term]
                out[name] = round(_clamp(value, 0.5, 1.8), 4)
            return out

        mods = {
            "warmth": 1.0 + 0.35 * v,
            "energy": 1.0 + 1.00 * terms["arousal_dev"],
            "verbosity": 1.0 + 0.25 * terms["pos_valence"] - 0.15 * terms["neg_valence"] - 0.50 * terms["hyper_arousal"],
            "directness": 1.0 - 0.30 * v,
            "caution": 1.0 + 0.40 * terms["neg_valence"] + 0.25 * terms["hyper_arousal"],
        }
        return {k: round(_clamp(x, 0.5, 1.8), 4) for k, x in mods.items()}

    def describe(self, state: AffectState) -> str:
        v, a = self._readout(state)
        if v >= 0.25 and a >= 0.55:
            return "excited"
        if v >= 0.25:
            return "content"
        if v <= -0.25 and a >= 0.55:
            return "tense"
        if v <= -0.25:
            return "low"
        return "neutral"


def analytic_half_life(series: Sequence[float], dt: float = 1.0) -> float:
    """Estimate a decay half-life from an observed relaxation curve (for tests)."""
    pts = [(i * dt, max(1e-9, abs(x))) for i, x in enumerate(series) if abs(x) > 1e-6]
    if len(pts) < 2:
        return float("nan")
    (t0, y0), (t1, y1) = pts[0], pts[-1]
    if t1 == t0 or y1 <= 0 or y0 <= 0:
        return float("nan")
    rate = math.log(y0 / y1) / (t1 - t0)
    return math.log(2) / rate
