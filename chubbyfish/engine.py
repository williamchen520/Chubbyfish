"""The facade: one object, one ``step`` call, one fully auditable record."""

from __future__ import annotations

import random
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from . import sampler
from . import prospect
from . import admission
from . import goal
from . import guards
from . import particles
from . import salience
from . import temperature
from . import uncertainty
from . import self_model as self_model_module
from . import user_model as user_model_module
from . import body_state as body_state_module
from . import emotion as emotion_module
from . import attention as attention_module
from . import development as development_module
from . import morality as morality_module
from . import echo as echo_module
from .memory import context as memory_context
from . import embedding as embedding_module
from . import future as future_module
from . import perception as perception_module
from . import visual
from .adaptive import AdaptiveModel
from .affect import AffectModel, AffectState
from .audit import AuditLogger
from .backends import PolicyBackend
from .backends.table import TablePolicy
from .appraisal import appraise, sequence_for
from .config import Config, load_config
from .evidence import HostileEvidence
from .memory import PersonalityMemory, is_memorable, memory_importance
from .redact import redact_text
from .router import ScenarioRouter
from .severity import estimate_severity
from .subjective_time import estimate as estimate_subjective_time
from .traits import TraitModel
from .types import (
    BEHAVIORS, TRAITS, EmotionEvent, EventEnvelope, PolicyFeatures, StepInput, StepOutput,
)


from .decision.utility import (
    EngineError,
    allowed_mask,
    elimination,
    elimination_steps,
    rare_choice_alert,
    score_features,
)


def _audit_event(event: Any) -> Dict[str, Any]:
    row = {"type": event.type, "intensity": event.intensity}
    if isinstance(event, EventEnvelope):
        row.update({
            "event_id": event.event_id,
            "occurred_at": event.occurred_at,
            "recorded_at": event.recorded_at,
            "source": event.source,
            "sequence": event.sequence,
            "payload": event.payload,
        })
    return row


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds")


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
        self.evidence = HostileEvidence(config.appraisal_cfg.get("evidence", {}))
        self.backend: PolicyBackend = self._make_backend(backend)
        self.rng = random.Random(seed)
        self.seed = seed
        self.echo_history: dict[str, dict] = {}
        self.last_behavior: Optional[str] = None
        self.goals: Dict[str, float] = dict(goal.DEFAULT)
        self._last_appraisal: Optional[Dict[str, Any]] = None
        particle_cfg = config.uncertainty_cfg.get("particles", {})
        self.particles: Optional[particles.StateParticleFilter] = (
            particles.StateParticleFilter(
                self.adaptive.states if self.adaptive is not None else {},
                particle_cfg,
                seed=seed,
            )
            if self.adaptive is not None and particle_cfg.get("enabled", True)
            else None
        )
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
        self.evidence.reset()
        self.echo_history = {}
        self.last_behavior = None
        self.goals = dict(goal.DEFAULT)
        self._last_appraisal = None
        particle_cfg = self.cfg.uncertainty_cfg.get("particles", {})
        self.particles = (
            particles.StateParticleFilter(
                self.adaptive.states if self.adaptive is not None else {},
                particle_cfg,
                seed=self.seed,
            )
            if self.adaptive is not None and particle_cfg.get("enabled", True)
            else None
        )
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

    def _effective_dt_turns(self, inp: StepInput) -> float:
        """Use real elapsed seconds when supplied, else legacy dt_turns."""
        if inp.elapsed_seconds is None:
            return float(inp.dt_turns)
        seconds_per_turn = float(
            self.cfg.raw.get("temporal", {}).get("seconds_per_turn", 60.0)
        )
        if seconds_per_turn <= 0:
            return float(inp.dt_turns)
        return max(0.0, float(inp.elapsed_seconds) / seconds_per_turn)

    def _elapsed_dt(self, elapsed_seconds: float) -> float:
        temporal = self.cfg.raw.get("temporal", {})
        seconds = min(
            max(0.0, float(elapsed_seconds)),
            float(temporal.get("max_gap_seconds", 259200.0)),
        )
        scale = float(temporal.get("seconds_per_turn", 60.0))
        return seconds / scale if scale > 0 else 0.0

    def advance_elapsed(self, elapsed_seconds: float, local_hour: float | None = None) -> None:
        """Fast-forward continuous state after loading a session.

        This is the P0-3 load-time catch-up: no event, no decision, no
        fabricated history.  It advances only time-dependent state.
        """
        dt = self._elapsed_dt(elapsed_seconds)
        if dt <= 0:
            return
        self.affect_state = self.affect_model.advance(
            self.affect_state, [], dt=dt, local_hour=local_hour,
        )
        self.evidence.update([], dt=dt)
        if self.adaptive is not None:
            self.adaptive.observe({}, dt=dt)
        if self.particles is not None and self.adaptive is not None:
            self.particles.update(self.adaptive.states, dt=dt)

    # -- the one public call ---------------------------------------------
    def step(self, inp: StepInput) -> StepOutput:
        cfg = self.cfg
        scenario_spec = cfg.scenario(inp.scenario)  # validates the label
        dt = self._effective_dt_turns(inp)
        objective_elapsed = inp.objective_elapsed_seconds
        if objective_elapsed is None:
            objective_elapsed = (
                inp.elapsed_seconds
                if inp.elapsed_seconds is not None
                else dt * float(self.cfg.raw.get("temporal", {}).get("seconds_per_turn", 60.0))
            )
        subjective_time = None

        affect_before = self.affect_state
        recall_ctx = memory_context.make_context(
            inp.local_hour, "engine", inp.context_summary or getattr(inp, "text", ""),
        )
        if self.memory is not None and inp.context_summary:
            try:
                self.memory.record_usage(self.run_id, inp.turn, inp.context_summary)
            except Exception:
                pass
        recalled = []
        if self.memory is not None and inp.context_summary:
            memory_block = cfg.memory_cfg
            memory_cfg = dict(memory_block.get("activation", {}))
            memory_cfg["spread"] = memory_block.get("spread", {})
            memory_cfg["consolidation"] = memory_block.get("consolidation", {})
            memory_cfg["tiers"] = memory_block.get("tiers", {})
            if memory_cfg.get("enabled", False):
                tier_cfg = dict(memory_cfg.get("tiers") or {})
                recall_fn = (
                    self.memory.recall_tiered
                    if tier_cfg.get("enabled", False) and tier_cfg.get("quota")
                    else self.memory.recall_activated
                )
                recalled = recall_fn(
                    self.run_id, inp.context_summary, current_turn=inp.turn,
                    k=3, activation_cfg=memory_cfg, rng=self.rng,
                    mood_dev=self.affect_model.tag(affect_before),
                    embedding_cfg=cfg.memory_cfg.get("embedding", {}),
                    person_id=(inp.person_identity or {}).get("person_id"),
                    context=recall_ctx,
                )
            else:
                recalled = self.memory.recall(
                    self.run_id, inp.context_summary, k=3, current_turn=inp.turn,
                    person_id=(inp.person_identity or {}).get("person_id"),
                    context=recall_ctx,
                )

        echo = echo_module.estimate(
            recalled,
            now=time.time(),
            cfg=cfg.affect_cfg.get("echo", {}),
            turn=inp.turn,
            history=self.echo_history,
            neutral=not bool(inp.events),
        )
        resolved = []
        affect_drivers = []
        emotion_cfg = cfg.raw.get("emotion", {})
        episode_drive = emotion_module.affect_bias(
            inp.emotion_episodes or [], emotion_cfg
        )
        rumination = emotion_module.rumination(
            inp.emotion_episodes or [], emotion_cfg.get("rumination", {})
        )
        body_drive = body_state_module.affect_bias(
            inp.body_state,
            cfg=cfg.affect_cfg.get("body_bias", {}),
            neutral=not bool(inp.events),
        )
        future_drive = future_module.affect_bias(inp.future)
        for source, drive in (
            ("episode", episode_drive), ("body", body_drive), ("future", future_drive)
        ):
            if drive["dv"] or drive["da"]:
                resolved.append((drive["dv"], drive["da"], 1.0))
                affect_drivers.append({"source": source, **drive})
        if rumination.get("active") and (rumination["dv"] or rumination["da"]):
            resolved.append((rumination["dv"], rumination["da"], 1.0))
            affect_drivers.append({
                "source": "rumination", "dv": rumination["dv"], "da": rumination["da"],
                "name": rumination["name"], "object": rumination["object"],
            })
        for event in inp.events:
            dv, da = cfg.resolve_event(event)
            resolved.append((dv, da, float(event.intensity)))
        if echo["enabled"] and (echo["dv"] or echo["da"]):
            resolved.append((echo["dv"], echo["da"], 1.0))
            affect_drivers.append({"source": "echo", "dv": echo["dv"], "da": echo["da"]})
            echo_module.remember(self.echo_history, echo, inp.turn)
        self.affect_state = self.affect_model.apply_events(
            self.affect_state, resolved, dt=dt,
            local_hour=inp.local_hour,
        )
        self.evidence.update(inp.events, dt=dt)
        tag_cfg = cfg.memory_cfg.get("tagging", {})
        if self.memory is not None and tag_cfg.get("enabled", False):
            try:
                self.memory.capture(
                    self.run_id, inp.turn, float(self.affect_state.arousal),
                    threshold=float(tag_cfg.get("arousal_threshold", 0.6)),
                    boost=float(tag_cfg.get("boost", 1.0)),
                )
            except Exception:
                pass

        reconsolidation = None
        recon_cfg = cfg.affect_cfg.get("echo", {}).get("reconsolidation", {})
        if (
            self.memory is not None
            and recalled
            and recon_cfg.get("enabled", False)
            and float(recon_cfg.get("rate", 0.05)) > 0
        ):
            reconsolidation = self.memory.reconsolidate(
                self.run_id,
                recalled,
                self.affect_model.tag(self.affect_state),
                rate=float(recon_cfg.get("rate", 0.05)),
                current_turn=inp.turn,
                window_turns=int(recon_cfg.get("window_turns", 4)),
            )

        traits = self.trait_model.drift() if self.trait_model.drift_enabled else self.trait_model.values

        focus = attention_module.select(
            inp.attention or [],
            attention_module.candidates(
                recalled=recalled,
                intentions=inp.intentions or [],
                due_intentions=inp.due_intentions or [],
                self_model=inp.self_model,
                user_model=inp.user_model,
                body_state=inp.body_state,
                affect=self.affect_state.as_dict(),
                percepts=inp.percepts or [],
            ),
            capacity=5,
        )
        inner_thought = attention_module.inner_thought(
            focus, self.affect_state.as_dict(), inp.body_state
        )
        subjective_time = estimate_subjective_time(
            objective_elapsed,
            self.affect_state.valence,
            self.affect_state.arousal,
            event_count=len(inp.events),
            memory_count=len(recalled),
        )

        if self.adaptive is not None:
            self.adaptive.observe(inp.feedback, dt=dt)

        goal_cfg = cfg.goal_cfg
        self.goals = goal.infer(
            inp.scenario, inp.context_summary or "", self.goals, goal_cfg
        )
        uncertainty_info = uncertainty.analyze(
            self.adaptive.states if self.adaptive is not None else {},
            self.adaptive.mode if self.adaptive is not None else "normal",
            cfg.uncertainty_cfg,
        )
        if self.particles is not None and self.adaptive is not None:
            uncertainty_info["particles"] = self.particles.update(
                self.adaptive.states, dt=dt
            )
        appraisal = appraise(
            inp.events,
            inp.feedback,
            self.adaptive.states if self.adaptive is not None else None,
            traits,
            inp.scenario,
            arousal=(self.affect_state.arousal + 1.0) / 2.0,
            goals=self.goals,
            previous=self._last_appraisal,
            momentum=float(cfg.appraisal_cfg.get("momentum", 0.3)),
            options={
                "anger_formula": cfg.appraisal_cfg.get("anger_formula", "legacy"),
                "asymmetric_momentum": bool(cfg.appraisal_cfg.get("asymmetric_momentum", False)),
                "hostile_evidence": self.evidence.evidence if self.evidence.enabled else 0.0,
                "evidence_confirmed": self.evidence.confirmed,
                "probe_gain": self.evidence.cfg.probe_gain,
                "boundary_bonus": self.evidence.cfg.boundary_bonus,
            },
            dt=dt,
        )
        emotion_regulation = emotion_module.regulate(
            emotion_module.derive(
                appraisal.emotions,
                scenario=inp.scenario,
                events=inp.events,
                body_state=inp.body_state,
            ),
            strategy=inp.regulation or "auto",
            body_state=inp.body_state,
        )
        emotion_cfg = cfg.raw.get("emotion", {})
        relief = emotion_module.relieve(
            inp.emotion_episodes or [],
            recalled,
            emotion_cfg.get("recall_relief", {}),
        )
        emotion_episodes = emotion_module.merge(
            relief["episodes"],
            emotion_regulation.get("episodes") or [],
            dt=dt,
            half_life_turns=float(emotion_cfg.get("episode_half_life_turns", 6.0)),
            max_episodes=int(emotion_cfg.get("max_episodes", 8)),
        )
        repair = {"episodes": emotion_episodes, "repaired": [], "closed": []}
        if inp.repair:
            repair = emotion_module.repair(
                emotion_episodes, emotion_cfg.get("repair", {})
            )
            emotion_episodes = repair["episodes"]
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
            entropy=float(uncertainty_info.get("entropy", 0.0)),
        )
        bias = dict(self.adaptive.logit_delta()) if self.adaptive is not None else {}
        if appraisal_bias:
            for name, value in appraisal_bias.items():
                bias[name] = bias.get(name, 0.0) + value
        goal_bias = goal.bias(self.goals, goal_cfg)
        for name, value in goal_bias.items():
            bias[name] = bias.get(name, 0.0) + value
        bias = bias or None
        logits, probs, allowed = score_features(cfg, self.backend, feats, inp.tool_available, bias)

        soft_mix = None
        mode_probs = uncertainty_info.get("mode_probs") or {}
        if (
            self.adaptive is not None
            and mode_probs
            and cfg.uncertainty_cfg.get("soft_mix", True)
        ):
            mixed_bias = dict(self.adaptive.logit_delta_mixed(mode_probs))
            for name, value in (appraisal_bias or {}).items():
                mixed_bias[name] = mixed_bias.get(name, 0.0) + value
            for name, value in goal_bias.items():
                mixed_bias[name] = mixed_bias.get(name, 0.0) + value
            mixed_logits, mixed_probs, _ = score_features(
                cfg, self.backend, feats, inp.tool_available, mixed_bias or None
            )
            soft_mix = {
                "mode_probs": {k: round(float(v), 4) for k, v in mode_probs.items()},
                "logits": [round(float(v), 6) for v in mixed_logits],
                "probs": [round(float(v), 6) for v in mixed_probs],
                "max_logit_delta_vs_hard": round(
                    max((abs(a - b) for a, b in zip(mixed_logits, logits)), default=0.0), 6
                ),
            }

        idx = sampler.sample(probs, self.rng)
        sampled_behavior = order[idx]
        behavior, behavior_override = guards.hostility_guard(
            sampled_behavior, inp.scenario, inp.context_summary or "", cfg.guard_cfg
        )
        sequence = (
            sequence_for(behavior, appraisal, self.adaptive.states if self.adaptive is not None else None, traits)
            if appraisal_cfg.get("enabled") and appraisal_cfg.get("sequence_enabled", True)
            else [behavior]
        )
        morality = morality_module.evaluate(
            behavior, inp.scenario, inp.self_model, inp.events
        )
        moral_drive = morality_module.affect_bias(morality)
        if moral_drive["dv"] or moral_drive["da"]:
            self.affect_state = self.affect_model.apply_events(
                self.affect_state,
                [(moral_drive["dv"], moral_drive["da"], 1.0)],
                dt=0.0,
                local_hour=inp.local_hour,
            )
            affect_drivers.append({"source": "morality", **moral_drive})

        visual_intent = visual.build(
            behavior,
            sequence,
            self.affect_state.as_dict(),
            self.adaptive.states if self.adaptive is not None else {},
            self.adaptive.mode if self.adaptive is not None else "normal",
            appraisal.as_dict(),
            cfg.visual_cfg,
            regulation=emotion_regulation,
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

        admission_record = None
        store_memory = False
        duplicate = None
        memory_text = inp.context_summary or ""
        if self.memory is not None and memory_text and is_memorable(memory_text):
            decision = admission.evaluate(
                self.memory,
                self.run_id,
                memory_text,
                inp.scenario,
                min(1.0, max(abs(self.affect_state.valence), abs(self.affect_state.arousal))),
                cfg,
                self.rng,
            )
            admission_record = decision["admission"]
            store_memory = decision["store"]
            duplicate = decision["duplicate"]

        action_cost = body_state_module.action_cost(behavior)
        record = {
            "audit_id": audit_id,
            "timestamp": _now(),
            "turn": inp.turn,
            "scenario": inp.scenario,
            "scenario_label": scenario_spec.get("label", inp.scenario),
            "scenario_meta": inp.scenario_meta or {},
            "context_summary": redact_text(inp.context_summary) if cfg.audit_cfg.get("include_context_summary", True) else "",
            "events": [_audit_event(e) for e in inp.events],
            "feedback": dict(inp.feedback or {}),
            "tool_available": inp.tool_available,
            "policy": self.backend.name,
            "temperature": round(sampling_temperature, 6),
            "temperature_suggested": round(temperature_suggested, 6),
            "prob_floor": float(sampling.get("prob_floor", 0.0)),
            "traits": traits,
            "affect": self.affect_state.as_dict(),
            "affect_features": dict(zip(affect_names, [round(x, 6) for x in affect_vec])),
            "hostile_evidence": self.evidence.as_dict(),
            "logits": {b: round(float(z), 6) for b, z in zip(order, logits)},
            "utilities": {b: round(float(z), 6) for b, z in zip(order, logits)},
            "probs": {b: round(float(p), 8) for b, p in zip(order, probs)},
            "allowed": [b for b, ok in zip(order, allowed) if ok],
            "masked": [b for b, ok in zip(order, allowed) if not ok],
            "eliminated_by": eliminated_by,
            "elimination_steps": elimination_steps,
            "prospect": prospect_info,
            "sampled": behavior,
            "sampled_raw": sampled_behavior,
            "behavior_override": behavior_override,
            "sampled_index": idx,
            "prev_behavior": self.last_behavior,
            "jump_tvd": round(jump, 6),
            "style": style,
            "affect_label": self.affect_model.describe(self.affect_state),
            "self_model_digest": self_model_module.digest(inp.self_model),
            "user_model_digest": user_model_module.digest(inp.user_model),
            "body_state_digest": body_state_module.digest(inp.body_state),
            "development_digest": development_module.digest(inp.development),
            "emotion_regulation": emotion_regulation,
            "emotion_episodes": emotion_episodes,
            "emotion_relief": relief.get("relieved") or [],
            "repair": {"repaired": repair.get("repaired") or [], "closed": repair.get("closed") or []},
            "morality": morality,
            "echo": echo,
            "reconsolidation": reconsolidation,
            "affect_before": affect_before.as_dict(),
            "affect_drivers": affect_drivers,
            "rumination": rumination,
            "future": inp.future,
            "action_cost": action_cost,
            "attention": focus,
            "percepts": list(inp.percepts or []),
            "inner_thought": inner_thought,
            "intentions": [
                {"id": row.get("id"), "status": row.get("status"), "due_at": row.get("due_at")}
                for row in (inp.intentions or [])
            ],
            "intentions_due": [
                {"id": row.get("id"), "due_at": row.get("due_at")}
                for row in (inp.due_intentions or [])
            ],
            "subjective_time": subjective_time,
            "adaptive": self.adaptive.describe() if self.adaptive is not None else None,
            "appraisal": appraisal.as_dict(),
            "goals": self.goals,
            "goal_bias": goal_bias,
            "uncertainty": uncertainty_info,
            "soft_mix": soft_mix,
            "sequence": sequence,
            "visual": visual_intent,
            "memory_recalled": len(recalled),
            "memory_admission": admission_record,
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

        structmem_owns_writes = bool(
            (cfg.memory_cfg.get("structmem") or {}).get("enabled", False)
        )
        if store_memory and memory_text and not structmem_owns_writes:
            if duplicate is not None:
                self.memory.reinforce(self.run_id, duplicate, inp.turn)
            else:
                importance = memory_importance(memory_text)
                if admission_record is not None:
                    importance = max(importance, 1.0 + 9.0 * float(admission_record.get("salience", 0.0)))
                embedding_cfg = cfg.memory_cfg.get("embedding", {})
                embedding_vec = None
                if embedding_module.enabled(embedding_cfg):
                    vectors = embedding_module.embed_texts(embedding_cfg, [memory_text])
                    embedding_vec = vectors[0] if vectors else None
                tier_cfg = dict(cfg.memory_cfg.get("tiers") or {})
                tier = None
                expires_at = None
                if tier_cfg.get("enabled", False):
                    tier = str(tier_cfg.get("default", "stm"))
                    if tier == "stm":
                        ttl = float(tier_cfg.get("stm_ttl_seconds", 259200))
                        expires_at = (
                            datetime.now(timezone.utc) + timedelta(seconds=max(60.0, ttl))
                        ).isoformat(timespec="seconds")
                self.memory.add(
                    self.run_id, inp.turn, memory_text, behavior,
                    importance=importance,
                    admission=admission_record,
                    affect_tag=self.affect_model.tag(self.affect_state),
                    person_id=(inp.person_identity or {}).get("person_id"),
                    tier=tier,
                    expires_at=expires_at,
                    source_kind="user",
                    confidence=1.0,
                    validated=True,
                    autobio_level="specific",
                    embedding=embedding_vec,
                    embedding_model=str(embedding_cfg.get("model", "")),
                    context=recall_ctx,
                )

        self.last_behavior = behavior
        self._last_appraisal = appraisal.as_dict()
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
            subjective_time=subjective_time,
            self_model=dict(inp.self_model) if inp.self_model else None,
            user_id=inp.user_id,
            user_model=dict(inp.user_model) if inp.user_model else None,
            person_identity=dict(inp.person_identity) if inp.person_identity else None,
            body_state=dict(inp.body_state) if inp.body_state else None,
            development=dict(inp.development) if inp.development else None,
            attention=focus,
            percepts=list(inp.percepts or []),
            perception_request=inp.perception_request,
            inner_thought=inner_thought,
            emotion_regulation=emotion_regulation,
            emotion_episodes=emotion_episodes,
            emotion_relief=relief.get("relieved") or [],
            repair={"repaired": repair.get("repaired") or [], "closed": repair.get("closed") or []},
            morality=morality,
            echo=echo,
            affect_drivers=affect_drivers,
            rumination=rumination,
            reconsolidation=reconsolidation,
            future=dict(inp.future) if inp.future else None,
            action_cost=action_cost,
            intentions=list(inp.intentions or []),
            intentions_due=list(inp.due_intentions or []),
            goals=self.goals,
            uncertainty=uncertainty_info,
            soft_mix=soft_mix,
            sequence=sequence,
            visual=visual_intent,
        )

    @staticmethod
    def _as_events(
        events: Sequence[Any],
        text_severity: Optional[float] = None,
    ) -> List[EmotionEvent]:
        """Accept EmotionEvent, bare type strings, or (type, intensity) tuples.

        Bare ``user_hostility`` events get lexical severity grading from the
        message text (patch P5, docs/20): "你真笨" and sustained abuse no
        longer land with identical force.  Pass an ``EmotionEvent`` or a
        ``(type, intensity)`` tuple to control the intensity explicitly.
        """
        normalised: List[EmotionEvent] = []
        for event in events:
            if isinstance(event, (EmotionEvent, EventEnvelope)):
                normalised.append(event)
            elif isinstance(event, str):
                intensity = 1.0
                if (
                    event == "user_hostility"
                    and text_severity is not None
                    and text_severity > 0.0
                ):
                    intensity = float(text_severity)
                normalised.append(EmotionEvent(event, intensity))
            elif isinstance(event, (tuple, list)) and event:
                intensity = float(event[1]) if len(event) > 1 else 1.0
                if (
                    str(event[0]) == "user_hostility"
                    and len(event) == 1
                    and text_severity is not None
                    and text_severity > 0.0
                ):
                    intensity = float(text_severity)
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
        elapsed_seconds: Optional[float] = None,
        objective_elapsed_seconds: Optional[float] = None,
        local_hour: Optional[float] = None,
        self_model: Optional[Dict[str, Any]] = None,
        user_id: str = "default",
        user_model: Optional[Dict[str, Any]] = None,
        person_identity: Optional[Dict[str, Any]] = None,
        body_state: Optional[Dict[str, Any]] = None,
        development: Optional[Dict[str, Any]] = None,
        future: Optional[Dict[str, Any]] = None,
        attention: Optional[Sequence[Dict[str, Any]]] = None,
        percepts: Optional[Sequence[Dict[str, Any]]] = None,
        regulation: str = "auto",
        emotion_episodes: Optional[Sequence[Dict[str, Any]]] = None,
        repair: bool = False,
        intentions: Optional[Sequence[Dict[str, Any]]] = None,
        due_intentions: Optional[Sequence[Dict[str, Any]]] = None,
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
                events=self._as_events(events, text_severity=estimate_severity(text)),
                context_summary=context_summary or text[:120],
                tool_available=tool_available,
                dt_turns=dt_turns,
                elapsed_seconds=elapsed_seconds,
                objective_elapsed_seconds=objective_elapsed_seconds,
                local_hour=local_hour,
                self_model=self_model,
                user_id=user_id,
                user_model=user_model,
                person_identity=person_identity,
                body_state=body_state,
                development=development,
                future=future,
                attention=list(attention or []),
                percepts=list(percepts or []),
                perception_request=perception_module.request_from_text(text),
                regulation=regulation,
                emotion_episodes=list(emotion_episodes or []),
                repair=repair,
                intentions=list(intentions or []),
                due_intentions=list(due_intentions or []),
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
            "hostile_evidence": self.evidence.as_dict(),
            "last_behavior": self.last_behavior,
            "goals": self.goals,
            "last_appraisal": self._last_appraisal,
            "state_particles": self.particles.export_state() if self.particles is not None else None,
            "turn": self.turn,
            "prev_scenario": self._prev_scenario,
            "adaptive": self.adaptive.export_state() if self.adaptive is not None else None,
            "echo_history": dict(self.echo_history),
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
                ref_valence=affect.get("ref_valence"),
                ref_arousal=affect.get("ref_arousal"),
                mood_valence=float(affect.get("mood_valence", 0.0)),
                mood_arousal=float(affect.get("mood_arousal", 0.0)),
            )
        self.evidence.restore(state.get("hostile_evidence"))
        self.last_behavior = state.get("last_behavior")
        self.goals = state.get("goals") or dict(goal.DEFAULT)
        self._last_appraisal = state.get("last_appraisal")
        if self.particles is not None and state.get("state_particles"):
            self.particles.restore_state(state["state_particles"])
        self.turn = int(state.get("turn", 0))
        self._prev_scenario = state.get("prev_scenario")
        if self.adaptive is not None and state.get("adaptive"):
            self.adaptive.restore_state(state["adaptive"])
        self.echo_history = {
            str(k): dict(v) for k, v in (state.get("echo_history") or {}).items()
            if isinstance(v, dict)
        }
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
