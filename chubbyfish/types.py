"""Data contracts for the Chubbyfish personality policy component.

Everything that crosses the component boundary lives here.  The public API is
intentionally tiny: ``StepInput`` in, ``StepOutput`` out, no framework types.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Canonical order matters: probability vectors, matrices and the MLP output
# layer all index behaviours by this tuple.
BEHAVIORS: Tuple[str, ...] = (
    "deliberate",   # 斟酌权衡表达
    "terse",        # 简洁直述
    "probe",        # 主动追问
    "soothe",       # 简短安抚
    "banter",       # 轻松闲聊
    "tool_report",  # 调用工具检索汇报
    "set_boundary", # 设边界/拒绝
    "handoff",      # 转交/超出能力
)

TRAITS: Tuple[str, ...] = (
    "prudence",    # 审慎度
    "tact",        # 委婉度
    "inquiry",     # 追问意愿
    "liveliness",  # 活跃度
    "empathy",     # 共情倾向
)


@dataclass(frozen=True)
class EmotionEvent:
    """A weak, event-level emotion pulse (not clinical affect recognition)."""

    type: str
    intensity: float = 1.0

    def __post_init__(self) -> None:
        if not 0.0 <= self.intensity <= 2.0:
            raise ValueError(f"event intensity out of range [0,2]: {self.intensity}")


@dataclass(frozen=True)
class EventEnvelope:
    """One event on the event line.

    ``occurred_at`` is when the event happened in the world; ``recorded_at`` is
    when Chubbyfish received it.  They differ for delayed/imported messages and
    must not be collapsed into one timestamp.
    """

    type: str
    intensity: float = 1.0
    occurred_at: Optional[str] = None
    recorded_at: Optional[str] = None
    source: str = "api"
    sequence: int = 0
    event_id: str = ""
    payload: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not 0.0 <= self.intensity <= 2.0:
            raise ValueError(f"event intensity out of range [0,2]: {self.intensity}")


@dataclass(frozen=True)
class StepInput:
    """One decision point.

    Parameters
    ----------
    scenario:
        Scenario tag, e.g. ``user_distress``; must exist in the codemap.
    turn:
        Monotonic turn counter inside the session (used for audit + features).
    events:
        Emotion pulses observed since the previous step.
    context_summary:
        Short natural-language summary from the memory layer.  Never used to
        rewrite traits; it is recorded in the audit log and may be used by the
        LLM realisation layer.
    tool_available:
        If False the ``tool_report`` branch is fully masked out.
    user_valence:
        Rough external estimate in [-1, 1], optional and weakly trusted.
    dt_turns:
        Elapsed time since the previous step, in turn-equivalents.
        Kept for compatibility; ignored for dynamics when ``elapsed_seconds``
        is supplied.
    elapsed_seconds:
        Real wall-clock time since the previous step.  Preferred over
        ``dt_turns`` when present.
    """

    scenario: str
    turn: int = 0
    events: Sequence[EmotionEvent] = ()
    context_summary: str = ""
    tool_available: bool = True
    user_valence: Optional[float] = None
    dt_turns: float = 1.0
    elapsed_seconds: Optional[float] = None
    # Used only for the subjective-time expression, never for dynamics.
    objective_elapsed_seconds: Optional[float] = None
    local_hour: Optional[float] = None
    self_model: Optional[Dict[str, Any]] = None
    user_id: str = "default"
    user_model: Optional[Dict[str, Any]] = None
    person_identity: Optional[Dict[str, Any]] = None
    body_state: Optional[Dict[str, Any]] = None
    development: Optional[Dict[str, Any]] = None
    future: Optional[Dict[str, Any]] = None
    attention: Optional[List[Dict[str, Any]]] = None
    percepts: Optional[List[Dict[str, Any]]] = None
    perception_request: Optional[Dict[str, Any]] = None
    regulation: str = "auto"
    emotion_episodes: Optional[List[Dict[str, Any]]] = None
    repair: bool = False
    intentions: Optional[List[Dict[str, Any]]] = None
    due_intentions: Optional[List[Dict[str, Any]]] = None
    scenario_meta: Optional[Dict[str, Any]] = None
    feedback: Optional[Dict[str, float]] = None


@dataclass(frozen=True)
class StepOutput:
    """The complete, auditable decision record for one step."""

    behavior: str
    probs: Dict[str, float]
    logits: Dict[str, float]
    traits: Dict[str, float]
    affect: Dict[str, float]
    style: Dict[str, float]
    allowed: List[str]
    masked: List[str]
    scenario: str
    policy: str
    audit_id: str
    timestamp: str
    turn: int
    alerts: Tuple[str, ...] = ()
    scenario_meta: Dict[str, Any] = field(default_factory=dict)
    mode: Optional[str] = None
    states: Dict[str, float] = field(default_factory=dict)
    weights_version: Optional[str] = None
    memories: List[Dict[str, Any]] = field(default_factory=list)
    appraisal: Dict[str, Any] = field(default_factory=dict)
    goals: Dict[str, float] = field(default_factory=dict)
    uncertainty: Dict[str, Any] = field(default_factory=dict)
    soft_mix: Optional[Dict[str, Any]] = None
    visual: Optional[Dict[str, Any]] = None
    sequence: List[str] = field(default_factory=list)
    eliminated_by: Dict[str, Dict[str, str]] = field(default_factory=dict)
    elimination_steps: List[Dict[str, Any]] = field(default_factory=list)
    temperature: float = 1.0
    temperature_suggested: Optional[float] = None
    subjective_time: Optional[Dict[str, Any]] = None
    self_model: Optional[Dict[str, Any]] = None
    user_id: str = "default"
    user_model: Optional[Dict[str, Any]] = None
    person_identity: Optional[Dict[str, Any]] = None
    body_state: Optional[Dict[str, Any]] = None
    development: Optional[Dict[str, Any]] = None
    future: Optional[Dict[str, Any]] = None
    action_cost: Optional[Dict[str, float]] = None
    attention: List[Dict[str, Any]] = field(default_factory=list)
    percepts: List[Dict[str, Any]] = field(default_factory=list)
    perception_request: Optional[Dict[str, Any]] = None
    inner_thought: str = ""
    emotion_regulation: Optional[Dict[str, Any]] = None
    emotion_episodes: List[Dict[str, Any]] = field(default_factory=list)
    emotion_relief: List[Dict[str, Any]] = field(default_factory=list)
    repair: Optional[Dict[str, Any]] = None
    morality: Optional[Dict[str, Any]] = None
    echo: Optional[Dict[str, Any]] = None
    affect_drivers: List[Dict[str, Any]] = field(default_factory=list)
    rumination: Optional[Dict[str, Any]] = None
    reconsolidation: Optional[List[Dict[str, Any]]] = None
    intentions: List[Dict[str, Any]] = field(default_factory=list)
    intentions_due: List[Dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "behavior": self.behavior,
            "probs": self.probs,
            "logits": self.logits,
            "utilities": dict(self.logits),
            "traits": self.traits,
            "affect": self.affect,
            "style": self.style,
            "allowed": self.allowed,
            "masked": self.masked,
            "eliminated_by": dict(self.eliminated_by),
            "elimination_steps": list(self.elimination_steps),
            "scenario": self.scenario,
            "policy": self.policy,
            "temperature": self.temperature,
            "temperature_suggested": self.temperature_suggested,
            "subjective_time": dict(self.subjective_time) if self.subjective_time else None,
            "self_model": dict(self.self_model) if self.self_model else None,
            "user_id": self.user_id,
            "user_model": dict(self.user_model) if self.user_model else None,
            "person_identity": dict(self.person_identity) if self.person_identity else None,
            "body_state": dict(self.body_state) if self.body_state else None,
            "development": dict(self.development) if self.development else None,
            "future": dict(self.future) if self.future else None,
            "action_cost": dict(self.action_cost) if self.action_cost else None,
            "attention": list(self.attention),
            "percepts": list(self.percepts),
            "perception_request": dict(self.perception_request) if self.perception_request else None,
            "inner_thought": self.inner_thought,
            "emotion_regulation": dict(self.emotion_regulation) if self.emotion_regulation else None,
            "emotion_episodes": list(self.emotion_episodes),
            "emotion_relief": list(self.emotion_relief),
            "repair": dict(self.repair) if self.repair else None,
            "morality": dict(self.morality) if self.morality else None,
            "echo": dict(self.echo) if self.echo else None,
            "affect_drivers": list(self.affect_drivers),
            "rumination": dict(self.rumination) if self.rumination else None,
            "reconsolidation": list(self.reconsolidation or []),
            "intentions": list(self.intentions),
            "intentions_due": list(self.intentions_due),
            "audit_id": self.audit_id,
            "timestamp": self.timestamp,
            "turn": self.turn,
            "alerts": list(self.alerts),
            "scenario_meta": dict(self.scenario_meta),
            "mode": self.mode,
            "states": dict(self.states),
            "weights_version": self.weights_version,
            "memories": list(self.memories),
            "appraisal": dict(self.appraisal),
            "goals": dict(self.goals),
            "uncertainty": dict(self.uncertainty),
            "soft_mix": dict(self.soft_mix) if self.soft_mix else None,
            "visual": dict(self.visual) if self.visual else None,
            "sequence": list(self.sequence),
        }


@dataclass(frozen=True)
class PolicyFeatures:
    """Backend-agnostic feature bundle (identical for table and MLP routes)."""

    traits: Tuple[float, ...]
    scenario: str
    scenario_index: int
    valence: float
    arousal: float
    turn: int
    first_turn: bool
    tool_available: bool
    last_behavior: Optional[str] = None
    affect_names: Tuple[str, ...] = ()
    affect_features: Tuple[float, ...] = ()

    def vector(self, behaviours: Sequence[str], n_scenarios: int) -> List[float]:
        """Fixed-order numeric encoding used by the MLP.

        Layout (default 8 scenarios / 6 behaviours -> 24 dims):
        traits(5) | scenario one-hot(K) | valence | arousal | turn/40 |
        first_turn | tool_available | last_behaviour one-hot(B)
        """
        scen = [0.0] * n_scenarios
        if 0 <= self.scenario_index < n_scenarios:
            scen[self.scenario_index] = 1.0
        last = [0.0] * len(behaviours)
        if self.last_behavior in behaviours:
            last[behaviours.index(self.last_behavior)] = 1.0
        return [
            *self.traits,
            *scen,
            float(self.valence),
            float(self.arousal),
            min(self.turn, 40) / 40.0,
            1.0 if self.first_turn else 0.0,
            1.0 if self.tool_available else 0.0,
            *last,
        ]
