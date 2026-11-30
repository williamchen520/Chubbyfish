"""The facade: one object, one ``step`` call, one fully auditable record."""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from . import sampler
from . import prospect
from . import temperature
from .adaptive import AdaptiveModel
from .affect import AffectModel, AffectState
from .audit import AuditLogger
from .backends import PolicyBackend
from .backends.table import TablePolicy
from .appraisal import appraise, sequence_for
from .config import Config, load_config
from .memory import PersonalityMemory, is_memorable
from .redact import redact_text
from .router import ScenarioRouter
from .traits import TraitModel
from .types import BEHAVIORS, TRAITS, EmotionEvent, PolicyFeatures, StepInput, StepOutput


class EngineError(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds")


def elimination_steps(
    cfg: Config,
    tool_available: bool,
    scenario: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """EBA-style hard elimination, applied aspect by aspect.

    Order matters: tool first, then safety, then scenario. A branch removed by
    an earlier aspect keeps that reason; later aspects cannot overwrite it.
    """
    steps: List[Dict[str, Any]] = []
    if not tool_available and "tool_report" in cfg.behaviors:
        steps.append({"aspect": "tool", "removed": ["tool_report"], "reason": "tool unavailable"})

    masking = cfg.raw.get("masking", {})
    safety = masking.get("safety", {})
    if safety.get("enabled"):
        forbidden = [b for b in safety.get("forbidden", []) if b in cfg.behaviors]
        if forbidden:
            steps.append({"aspect": "safety", "removed": forbidden, "reason": "safety policy"})

    scenario_block = masking.get("scenario", {})
    if scenario_block.get("enabled") and scenario:
        forbidden = [b for b in scenario_block.get("forbidden", {}).get(scenario, []) if b in cfg.behaviors]
        if forbidden:
            steps.append({"aspect": "scenario", "removed": forbidden, "reason": f"not allowed in {scenario}"})
    return steps


def elimination(
    cfg: Config,
    tool_available: bool,
    scenario: Optional[str] = None,
) -> tuple[Dict[str, Dict[str, str]], List[Dict[str, Any]]]:
    removed: Dict[str, Dict[str, str]] = {}
    steps = elimination_steps(cfg, tool_available, scenario)
    for step in steps:
        for behavior in step["removed"]:
            removed.setdefault(behavior, {"aspect": step["aspect"], "reason": step["reason"]})
    return removed, steps


def allowed_mask(cfg: Config, tool_available: bool, scenario: Optional[str] = None) -> List[bool]:
    removed, _ = elimination(cfg, tool_available, scenario)
    return [name not in removed for name in cfg.behaviors]


def rare_choice_alert(probability: float, threshold: float) -> Optional[str]:
    if probability < float(threshold):
        return f"rare_choice(p={probability:.3f},threshold={float(threshold):.2f})"
    return None


def score_features(
    cfg: Config,
    backend: PolicyBackend,
    feats: PolicyFeatures,
    tool_available: bool,
    logit_bias: Optional[Dict[str, float]] = None,
) -> tuple[List[float], List[float], List[bool]]:
    """Shared decision maths: logits -> mask -> softmax -> floor.

    Kept as a free function so the MLP teacher, the dataset generator and the
    live engine cannot drift apart.
    """
    allowed = allowed_mask(cfg, tool_available, feats.scenario)
    logits = backend.logits(feats, cfg)
    if len(logits) != len(cfg.behaviors):
        raise EngineError(
            f"backend returned {len(logits)} logits for {len(cfg.behaviors)} behaviours"
        )
    if logit_bias:
        logits = [float(z) + float(logit_bias.get(name, 0.0))
                  for z, name in zip(logits, cfg.behaviors)]
    if cfg.prospect_cfg.get("enabled"):
        reference = prospect.reference_utilities(cfg, feats.scenario)
        logits = prospect.adjust(
            logits, reference, cfg.behaviors,
            float(cfg.prospect_cfg.get("loss_aversion", 1.5)),
        )
    sampling = cfg.sampling
    probs = sampler.finalize(
        logits,
        allowed,
        temperature=float(sampling.get("temperature", 1.0)),
        floor=float(sampling.get("prob_floor", 0.0)),
    )
    return logits, probs, allowed


class PersonalityEngine:
    """Personality policy component.

    Parameters
    ----------
    config:
        A loaded :class:`~chubbyfish.config.Config`.
    backend:
        ``"table"`` (default), ``"mlp"`` or any object implementing
        ``logits(features, config)``.  The engine itself never branches on which
        backend is active.
    seed:
        Seed for reproducible sampling.
    audit_path:
        Overrides ``audit.path`` from the config.
    """

    def __init__(
        self,
        config: Config,
        backend: str | PolicyBackend = "table",
        seed: Optional[int] = None,
        audit_path: Optional[str | Path] = None,
        run_id: Optional[str] = None,
        audit: Optional[bool] = None,
        weights: Optional[str] = None,
        memory: Optional[PersonalityMemory] = None,
    ) -> None:
        self.cfg = config
        self.memory = memory
        self.trait_model = TraitModel(config.raw["personality"])
        adaptive_cfg = config.raw.get("adaptive", {})
        self.weights_key = weights
        self.adaptive: Optional[AdaptiveModel] = (
            AdaptiveModel(adaptive_cfg, self.trait_model.initial_values, weights)
            if adaptive_cfg.get("enabled") else None
        )
        self.affect_model = AffectModel(config.affect_cfg)
        self.affect_state: AffectState = self.affect_model.initial()
        self.backend: PolicyBackend = self._make_backend(backend)
        self.rng = random.Random(seed)
        self.seed = seed
        self.last_behavior: Optional[str] = None
        self._prev_probs: Optional[List[float]] = None
        self._prev_scenario: Optional[str] = None
        self._router: Optional[ScenarioRouter] = None
        self.turn = 0
        self.run_id = run_id or datetime.now().strftime("r%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:4]

        audit_cfg = config.audit_cfg
        path = audit_path or audit_cfg.get("path", "out/audit.jsonl")
        enabled = bool(audit_cfg.get("enabled", True)) if audit is None else bool(audit)
        self.audit = AuditLogger(
            path=path,
            run_id=self.run_id,
            config_digest=config.digest,
            personality_id=config.personality_id,
            enabled=enabled,
        )

    # -- construction -----------------------------------------------------
    def _make_backend(self, backend: str | PolicyBackend) -> PolicyBackend:
        if isinstance(backend, str):
            if backend == "table":
                return TablePolicy()
            if backend == "mlp":
                from .backends.mlp import MLPPolicy

                path = Path(self.cfg.sampling.get("mlp_weights", "out/mlp_policy.npz"))
                if not path.is_absolute():
                    path = self.cfg.codemap_path.parent.parent / path
                return MLPPolicy(path)
            raise EngineError(f"unknown backend {backend!r}")
        if not hasattr(backend, "logits"):
            raise EngineError("custom backend must implement logits(features, config)")
        return backend

    @classmethod
    def from_config(
        cls,
        personality: str | Path,
        codemap: Optional[str | Path] = None,
        backend: str = "table",
        seed: Optional[int] = None,
        audit_path: Optional[str | Path] = None,
    ) -> "PersonalityEngine":
        return cls(load_config(personality, codemap), backend=backend, seed=seed, audit_path=audit_path)

    # -- lifecycle --------------------------------------------------------
    def reset(self, seed: Optional[int] = None) -> None:
        self.trait_model.reset()
        if self.adaptive is not None:
            self.adaptive = AdaptiveModel(self.cfg.adaptive_cfg, self.trait_model.initial_values,
                                          self.weights_key)
        self.affect_state = self.affect_model.initial()
        self.last_behavior = None
        self._prev_probs = None
        self._prev_scenario = None
        self.turn = 0
        if seed is not None:
            self.seed = seed
            self.rng = random.Random(seed)

    def close(self) -> None:
        self.audit.close()

    def set_backend(self, backend: str | PolicyBackend) -> None:
        """Hot-swap the policy backend; the caller code and state stay valid."""
        self.backend = self._make_backend(backend)

    def __enter__(self) -> "PersonalityEngine":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    # -- the one public call ---------------------------------------------
    def step(self, inp: StepInput) -> StepOutput:
        cfg = self.cfg
        scenario_spec = cfg.scenario(inp.scenario)  # validates the label

        resolved = []
        for event in inp.events:
            dv, da = cfg.resolve_event(event)
            resolved.append((dv, da, float(event.intensity)))
        self.affect_state = self.affect_model.apply_events(
            self.affect_state, resolved, dt=inp.dt_turns
        )

        traits = self.trait_model.drift() if self.trait_model.drift_enabled else self.trait_model.values

        recalled = []
        if self.memory is not None and inp.context_summary:
            memory_block = cfg.memory_cfg
            memory_cfg = dict(memory_block.get("activation", {}))
            memory_cfg["spread"] = memory_block.get("spread", {})
            memory_cfg["consolidation"] = memory_block.get("consolidation", {})
            if memory_cfg.get("enabled", False):
                recalled = self.memory.recall_activated(
                    self.run_id, inp.context_summary, current_turn=inp.turn,
                    k=3, activation_cfg=memory_cfg, rng=self.rng,
                )
            else:
                recalled = self.memory.recall(self.run_id, inp.context_summary, k=3, current_turn=inp.turn)

        if self.adaptive is not None:
            self.adaptive.observe(inp.feedback)

        appraisal = appraise(
            inp.events,
            inp.feedback,
            self.adaptive.states if self.adaptive is not None else None,
            traits,
            inp.scenario,
            arousal=(self.affect_state.arousal + 1.0) / 2.0,
        )
        appraisal_cfg = cfg.appraisal_cfg
        appraisal_bias = None
        if appraisal_cfg.get("enabled"):
            gain = float(appraisal_cfg.get("tendency_gain", 0.6))
            appraisal_bias = {name: gain * value for name, value in appraisal.tendency.items()}

        affect_names = tuple(cfg.modulation.get("affect_features", []))
        affect_vec = tuple(self.affect_model.features(self.affect_state, affect_names))

        feats = PolicyFeatures(
            traits=tuple(traits[k] for k in TRAITS),
            scenario=inp.scenario,
            scenario_index=cfg.scenario_ids.index(inp.scenario),
            valence=self.affect_state.valence,
            arousal=self.affect_state.arousal,
            turn=inp.turn,
            first_turn=inp.turn == 0,
            tool_available=inp.tool_available,
            last_behavior=self.last_behavior,
            affect_names=affect_names,
            affect_features=affect_vec,
        )

        order = cfg.behaviors
        sampling = cfg.sampling
        sampling_temperature = float(sampling.get("temperature", 1.0))
        temperature_suggested = temperature.suggest_temperature(
            sampling_temperature,
            self.adaptive.states if self.adaptive is not None else {},
            cfg,
        )
        bias = dict(self.adaptive.logit_delta()) if self.adaptive is not None else {}
        if appraisal_bias:
            for name, value in appraisal_bias.items():
                bias[name] = bias.get(name, 0.0) + value
        bias = bias or None
        logits, probs, allowed = score_features(cfg, self.backend, feats, inp.tool_available, bias)
        idx = sampler.sample(probs, self.rng)
        behavior = order[idx]
        sequence = (
            sequence_for(behavior, appraisal, self.adaptive.states if self.adaptive is not None else None, traits)
            if appraisal_cfg.get("enabled") and appraisal_cfg.get("sequence_enabled", True)
            else [behavior]
        )

        style = self.affect_model.style_modifiers(self.affect_state)

        alerts = self._check_invariants(probs, traits, allowed)
        rare_threshold = float(cfg.audit_cfg.get("rare_prob_threshold", 0.08))
        rare = rare_choice_alert(probs[idx], rare_threshold)
        if rare:
            alerts.append(rare)
        jump = 0.0
        if self._prev_probs is not None:
            jump = sampler.tvd(self._prev_probs, probs)
            threshold = float(sampling.get("jump_alert_tvd", 0.6))
            # Only call it a jump inside the same scenario: moving from
            # small-talk to a distress disclosure *should* move the distribution.
            if jump > threshold and inp.scenario == self._prev_scenario:
                alerts.append(f"behavior_jump(tvd={jump:.3f})")

        audit_id = f"{self.run_id}-{self.turn:05d}-{uuid.uuid4().hex[:6]}"
        eliminated_by, steps = elimination(cfg, inp.tool_available, inp.scenario)
        elimination_steps = steps
        prospect_info = None
        if cfg.prospect_cfg.get("enabled"):
            reference = prospect.reference_utilities(cfg, inp.scenario)
            prospect_info = {
                "enabled": True,
                "loss_aversion": float(cfg.prospect_cfg.get("loss_aversion", 1.5)),
                "reference": {b: round(float(reference[b]), 6) for b in order},
            }
        record = {
            "audit_id": audit_id,
            "timestamp": _now(),
            "turn": inp.turn,
            "scenario": inp.scenario,
            "scenario_label": scenario_spec.get("label", inp.scenario),
            "scenario_meta": inp.scenario_meta or {},
            "context_summary": redact_text(inp.context_summary) if cfg.audit_cfg.get("include_context_summary", True) else "",
            "events": [{"type": e.type, "intensity": e.intensity} for e in inp.events],
            "feedback": dict(inp.feedback or {}),
            "tool_available": inp.tool_available,
            "policy": self.backend.name,
            "temperature": round(sampling_temperature, 6),
            "temperature_suggested": round(temperature_suggested, 6),
            "prob_floor": float(sampling.get("prob_floor", 0.0)),
            "traits": traits,
            "affect": self.affect_state.as_dict(),
            "affect_features": dict(zip(affect_names, [round(x, 6) for x in affect_vec])),
            "logits": {b: round(float(z), 6) for b, z in zip(order, logits)},
            "utilities": {b: round(float(z), 6) for b, z in zip(order, logits)},
            "probs": {b: round(float(p), 8) for b, p in zip(order, probs)},
            "allowed": [b for b, ok in zip(order, allowed) if ok],
            "masked": [b for b, ok in zip(order, allowed) if not ok],
            "eliminated_by": eliminated_by,
            "elimination_steps": elimination_steps,
            "prospect": prospect_info,
            "sampled": behavior,
            "sampled_index": idx,
            "prev_behavior": self.last_behavior,
            "jump_tvd": round(jump, 6),
            "style": style,
            "affect_label": self.affect_model.describe(self.affect_state),
            "adaptive": self.adaptive.describe() if self.adaptive is not None else None,
            "appraisal": appraisal.as_dict(),
            "sequence": sequence,
            "memory_recalled": len(recalled),
            "memory_activation": [
                {
                    "turn": row.get("turn"),
                    "activation": row.get("activation"),
                    "level": row.get("activation_level"),
                    "spread_from": row.get("spread_from"),
                    "spread_hops": row.get("spread_hops", 0),
                    "spread_path": row.get("spread_path", []),
                }
                for row in recalled
            ],
            "alerts": alerts,
        }
        self.audit.write(record)

        if self.memory is not None and inp.context_summary and is_memorable(inp.context_summary):
            self.memory.add(self.run_id, inp.turn, inp.context_summary, behavior)

        self.last_behavior = behavior
        self._prev_probs = probs
        self._prev_scenario = inp.scenario
        self.turn = inp.turn + 1

        return StepOutput(
            behavior=behavior,
            probs=record["probs"],
            logits=record["logits"],
            traits=traits,
            affect=self.affect_state.as_dict(),
            style=style,
            allowed=record["allowed"],
            masked=record["masked"],
            eliminated_by=eliminated_by,
            elimination_steps=elimination_steps,
            scenario=inp.scenario,
            policy=self.backend.name,
            temperature=sampling_temperature,
            temperature_suggested=temperature_suggested,
            audit_id=audit_id,
            timestamp=record["timestamp"],
            turn=inp.turn,
            alerts=tuple(alerts),
            scenario_meta=dict(inp.scenario_meta or {}),
            mode=self.adaptive.mode if self.adaptive is not None else None,
            states=dict(self.adaptive.states) if self.adaptive is not None else {},
            weights_version=self.adaptive.weights_version if self.adaptive is not None else None,
            memories=recalled,
            appraisal=appraisal.as_dict(),
            sequence=sequence,
        )

    @staticmethod
    def _as_events(events: Sequence[Any]) -> List[EmotionEvent]:
        """Accept EmotionEvent, bare type strings, or (type, intensity) tuples."""
        normalised: List[EmotionEvent] = []
        for event in events:
            if isinstance(event, EmotionEvent):
                normalised.append(event)
            elif isinstance(event, str):
                normalised.append(EmotionEvent(event))
            elif isinstance(event, (tuple, list)) and event:
                intensity = float(event[1]) if len(event) > 1 else 1.0
                normalised.append(EmotionEvent(str(event[0]), intensity))
            else:
                raise EngineError(f"unsupported emotion event: {event!r}")
        return normalised

    # -- convenience: route text, then decide ------------------------------
    def step_message(
        self,
        text: str,
        turn: Optional[int] = None,
        events: Sequence[Any] = (),
        tool_available: bool = True,
        tool_result: bool = False,
        context_summary: str = "",
        dt_turns: float = 1.0,
        feedback: Optional[Dict[str, float]] = None,
    ) -> StepOutput:
        """Route free text to a scenario with the configured rules, then step."""
        if self._router is None:
            self._router = ScenarioRouter(self.cfg)
        route = self._router.route(
            text, tool_result=tool_result, prev_scenario=self._prev_scenario
        )
        return self.step(
            StepInput(
                scenario=route.scenario,
                turn=self.turn if turn is None else turn,
                events=self._as_events(events),
                context_summary=context_summary or text[:120],
                tool_available=tool_available,
                dt_turns=dt_turns,
                scenario_meta=route.as_dict(),
                feedback=feedback,
            )
        )

    # -- session state -----------------------------------------------------
    def export_state(self) -> Dict[str, Any]:
        """Serialisable state for persistence; timestamps and rng excluded."""
        return {
            "traits": self.trait_model.values,
            "affect": self.affect_state.as_dict(),
            "last_behavior": self.last_behavior,
            "turn": self.turn,
            "prev_scenario": self._prev_scenario,
            "adaptive": self.adaptive.export_state() if self.adaptive is not None else None,
        }

    def restore_state(self, state: Dict[str, Any]) -> None:
        traits = state.get("traits")
        if traits:
            self.trait_model.update(traits)
        affect = state.get("affect") or {}
        if affect:
            self.affect_state = AffectState(
                float(affect.get("valence", self.affect_state.valence)),
                float(affect.get("arousal", self.affect_state.arousal)),
                float(affect.get("t", 0.0)),
            )
        self.last_behavior = state.get("last_behavior")
        self.turn = int(state.get("turn", 0))
        self._prev_scenario = state.get("prev_scenario")
        if self.adaptive is not None and state.get("adaptive"):
            self.adaptive.restore_state(state["adaptive"])
        # jump alerts restart after a restore: we do not persist the old vector
        self._prev_probs = None

    # -- checks -----------------------------------------------------------
    def _check_invariants(
        self, probs: List[float], traits: Dict[str, float], allowed: List[bool]
    ) -> List[str]:
        alerts: List[str] = []
        total = sum(probs)
        if abs(total - 1.0) > 1e-6:
            alerts.append(f"probability_sum={total:.6f}")
        if any(p < 0 or p > 1 for p in probs):
            alerts.append("probability_out_of_bounds")
        bounds = self.cfg.bounds()
        for trait, value in traits.items():
            lo, hi = bounds.get(trait, (0.0, 1.0))
            if not lo - 1e-9 <= value <= hi + 1e-9:
                alerts.append(f"trait_out_of_bounds({trait}={value})")
        if any(ok and p == 0 for ok, p in zip(allowed, probs)):
            alerts.append("available_branch_zero_probability")
        return alerts

    def summary(self) -> Dict[str, Any]:
        return {
            "personality_id": self.cfg.personality_id,
            "personality_label": self.cfg.personality_label,
            "config_digest": self.cfg.digest,
            "codemap_version": self.cfg.codemap_version,
            "backend": self.backend.name,
            "backend_meta": self.backend.meta() if hasattr(self.backend, "meta") else {},
            "behaviors": list(self.cfg.behaviors),
            "scenarios": list(self.cfg.scenario_ids),
            "audit_path": str(self.audit.path),
            "run_id": self.run_id,
            "seed": self.seed,
            "adaptive": self.adaptive is not None,
            "weights_version": self.adaptive.weights_version if self.adaptive is not None else None,
            "memory": str(self.memory.path) if self.memory is not None else None,
        }
