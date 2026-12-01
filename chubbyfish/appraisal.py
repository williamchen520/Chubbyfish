"""OCC-style appraisal: turn events/feedback into emotions and a behaviour pull.

This is the structured layer that sits between raw feedback and the policy:

    events + feedback + relationship state + traits
        -> goal congruence / agency / control / norm violation
        -> joy / anger / sadness / anxiety / fatigue
        -> per-behaviour tendency + optional two-act sequence

It is deliberately rule-based. The point is to make the intermediate variables
inspectable before adding any learned residual (see docs/19).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence

EVENT_VALENCE = {
    "user_praise": 0.9,
    "intimacy": 0.7,
    "user_distress": -0.5,
    "tool_failure": -0.6,
    "fatigue": -0.4,
    "long_silence": -0.2,
    "task_success": 0.8,
    "user_hostility": -1.0,
}

DEFAULT_STATES = {
    "trust": 0.5,
    "rapport": 0.0,
    "patience": 0.7,
    "fatigue": 0.2,
    "safety": 0.7,
    "engagement": 0.6,
}


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


@dataclass
class Appraisal:
    goal_congruence: float
    agency: float
    control: float
    norm_violation: float
    uncertainty: float
    emotions: Dict[str, float] = field(default_factory=dict)
    tendency: Dict[str, float] = field(default_factory=dict)
    goals: Dict[str, float] = field(default_factory=dict)
    trend: Dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, object]:
        return {
            "goal_congruence": round(self.goal_congruence, 4),
            "agency": round(self.agency, 4),
            "control": round(self.control, 4),
            "norm_violation": round(self.norm_violation, 4),
            "uncertainty": round(self.uncertainty, 4),
            "emotions": {k: round(v, 4) for k, v in self.emotions.items()},
            "tendency": {k: round(v, 4) for k, v in self.tendency.items()},
            "goals": {k: round(v, 4) for k, v in self.goals.items()},
            "trend": {k: round(v, 4) for k, v in self.trend.items()},
        }


def appraise(
    events: Iterable[object],
    feedback: Dict[str, float] | None,
    states: Dict[str, float] | None,
    traits: Dict[str, float],
    scenario: str,
    arousal: float = 0.3,
    goals: Dict[str, float] | None = None,
    previous: Dict[str, object] | None = None,
    momentum: float = 0.3,
    options: Optional[Dict[str, Any]] = None,
    dt: float = 1.0,
) -> Appraisal:
    """OCC appraisal with optional refinements (see docs/20).

    ``options`` keys (all optional, legacy behaviour when absent):

    * ``anger_formula``: ``"simplified"`` drops the compounded control floor
      from the anger intensity (patch P2).
    * ``asymmetric_momentum``: emotions rise instantly and decay smoothly
      (``max(new, prior * 0.5**(dt/4))``) instead of the symmetric blend
      that drags new reactions toward the old state (patch P3).
    * ``hostile_evidence`` / ``evidence_confirmed`` / ``probe_gain`` /
      ``boundary_bonus``: hostile-intent evidence from ``evidence.py`` --
      unconfirmed evidence pulls ``probe`` up (attribution checking),
      confirmed evidence pulls ``set_boundary`` up (patch P4).
    """
    opts = options or {}
    state = dict(DEFAULT_STATES)
    state.update(states or {})
    feedback = feedback or {}

    event_list = []
    for event in events:
        event_type = getattr(event, "type", event)
        intensity = float(getattr(event, "intensity", 1.0))
        event_list.append((str(event_type), intensity))

    event_valence = sum(EVENT_VALENCE.get(name, 0.0) * intensity for name, intensity in event_list)
    event_valence = max(-1.0, min(1.0, event_valence))
    explicit = float(feedback.get("explicit", 0.0))
    task = float(feedback.get("task", 0.0))
    text = float(feedback.get("text", 0.0))
    valence = _clamp(0.5 * event_valence + 0.3 * explicit + 0.15 * task + 0.05 * text, -1.0, 1.0)

    hostility = sum(i for name, i in event_list if name == "user_hostility")
    norm_violation = _clamp(max(0.0, -explicit) * 0.7 + hostility * 0.5 + max(0.0, -text) * 0.3)
    agency = 1.0 if any(name.startswith("user_") or name == "intimacy" for name, _ in event_list) else 0.35
    if not event_list and explicit:
        agency = 0.8
    control = _clamp(0.5 * state["patience"] + 0.3 * (1.0 - state["fatigue"]) + 0.2 * state["safety"])
    uncertainty = 0.6 if scenario == "ambiguous_request" else 0.2
    if not event_list and not feedback:
        uncertainty = 0.4

    empathy = float(traits.get("empathy", 0.5))
    arousal_n = _clamp(float(arousal))
    joy = max(0.0, valence) * (0.5 + 0.5 * empathy)
    if opts.get("anger_formula") == "simplified":
        # P2: keep the meaningful multipliers (norm violation, agency, arousal)
        # and drop the compounded control floor, which was damping every anger
        # expression by a further x0.5-x0.75 regardless of situation.
        anger = max(0.0, -valence) * norm_violation * agency * (0.75 + 0.5 * arousal_n)
    else:
        anger = max(0.0, -valence) * norm_violation * agency * (0.5 + 0.5 * control) * (0.5 + 0.5 * arousal_n)
    sadness = max(0.0, -valence) * (1.0 - control) * (0.5 + 0.5 * empathy) * (0.5 + 0.5 * (1.0 - arousal_n))
    anxiety = max(0.0, -valence) * uncertainty * (1.0 - control) * (0.5 + 0.5 * arousal_n)
    fatigue = _clamp((state["fatigue"] - 0.35) * 1.2)

    emotions = {
        "joy": round(_clamp(joy), 4),
        "anger": round(_clamp(anger), 4),
        "sadness": round(_clamp(sadness), 4),
        "anxiety": round(_clamp(anxiety), 4),
        "fatigue": round(_clamp(fatigue), 4),
    }
    trend = {}
    prior = (previous or {}).get("emotions") or {}
    if prior:
        if opts.get("asymmetric_momentum"):
            # P3: rise instantly, fall smoothly.  The prior decays with a
            # short half-life instead of blending the new observation away.
            persistence = 0.5 ** (max(0.0, float(dt)) / 4.0)
            for key in emotions:
                old = float(prior.get(key, 0.0))
                trend[key] = round(emotions[key] - old, 4)
                emotions[key] = round(max(emotions[key], old * persistence), 4)
        else:
            alpha = max(0.0, min(1.0, float(momentum)))
            for key in emotions:
                old = float(prior.get(key, 0.0))
                trend[key] = round(emotions[key] - old, 4)
                emotions[key] = round((1.0 - alpha) * emotions[key] + alpha * old, 4)

    tendency = {
        "soothe": 0.8 * sadness + 0.4 * anxiety - 0.2 * anger,
        "set_boundary": 1.1 * anger + 0.5 * norm_violation,
        "terse": 0.9 * fatigue + 0.2 * anger,
        "banter": 0.7 * joy - 0.3 * fatigue,
        "probe": 0.3 * anxiety,
        "handoff": 0.5 * fatigue,
        "deliberate": 0.2 * _clamp(abs(valence)),
        "tool_report": 0.0,
    }
    if opts.get("hostile_evidence"):
        evidence = float(opts["hostile_evidence"])
        if not bool(opts.get("evidence_confirmed", False)):
            # P4: ambiguous hostility -> attribution checking, not escalation.
            probe_gain = float(opts.get("probe_gain", 1.2))
            tendency["probe"] = tendency.get("probe", 0.0) + probe_gain * evidence
        else:
            boundary_bonus = float(opts.get("boundary_bonus", 0.5))
            tendency["set_boundary"] = tendency.get("set_boundary", 0.0) + boundary_bonus
    tendency = {k: round(v, 4) for k, v in tendency.items() if abs(v) > 1e-6}

    return Appraisal(
        goal_congruence=round(valence, 4),
        agency=round(agency, 4),
        control=round(control, 4),
        norm_violation=round(norm_violation, 4),
        uncertainty=round(uncertainty, 4),
        emotions=emotions,
        tendency=tendency,
        goals=dict(goals or {}),
        trend=trend,
    )


def sequence_for(
    primary: str,
    appraisal: Appraisal,
    states: Dict[str, float] | None,
    traits: Dict[str, float],
) -> List[str]:
    """Optional two-act reply: a boundary followed by soothing, etc."""
    state = dict(DEFAULT_STATES)
    state.update(states or {})
    empathy = float(traits.get("empathy", 0.5))
    anger = appraisal.emotions.get("anger", 0.0)
    sadness = appraisal.emotions.get("sadness", 0.0)
    fatigue = appraisal.emotions.get("fatigue", 0.0)

    if primary == "set_boundary" and anger >= 0.2 and (state["rapport"] > 0.05 or empathy >= 0.65):
        return [primary, "soothe"]
    if primary == "terse" and anger >= 0.3:
        return [primary, "soothe"]
    if primary == "soothe" and fatigue >= 0.55:
        return [primary, "terse"]
    if primary == "banter" and fatigue >= 0.6:
        return [primary, "terse"]
    if primary == "probe" and sadness >= 0.35 and state["trust"] >= 0.5:
        return [primary, "soothe"]
    return [primary]
