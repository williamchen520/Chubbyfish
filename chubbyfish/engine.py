"""The facade: one object, one ``step`` call, one fully auditable record."""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import sampler
from .affect import AffectModel, AffectState
from .audit import AuditLogger
from .backends import PolicyBackend
from .backends.table import TablePolicy
from .config import Config, load_config
from .traits import TraitModel
from .types import BEHAVIORS, TRAITS, PolicyFeatures, StepInput, StepOutput


class EngineError(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds")


def allowed_mask(cfg: Config, tool_available: bool) -> List[bool]:
    order = cfg.behaviors
    allowed = [True] * len(order)
    if not tool_available and "tool_report" in order:
        allowed[order.index("tool_report")] = False
    return allowed


def score_features(
    cfg: Config, backend: PolicyBackend, feats: PolicyFeatures, tool_available: bool
) -> tuple[List[float], List[float], List[bool]]:
    """Shared decision maths: logits -> mask -> softmax -> floor.

    Kept as a free function so the MLP teacher, the dataset generator and the
    live engine cannot drift apart.
    """
    allowed = allowed_mask(cfg, tool_available)
    logits = backend.logits(feats, cfg)
    if len(logits) != len(cfg.behaviors):
        raise EngineError(
            f"backend returned {len(logits)} logits for {len(cfg.behaviors)} behaviours"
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
    ) -> None:
        self.cfg = config
        self.trait_model = TraitModel(config.raw["personality"])
        self.affect_model = AffectModel(config.affect_cfg)
        self.affect_state: AffectState = self.affect_model.initial()
        self.backend: PolicyBackend = self._make_backend(backend)
        self.rng = random.Random(seed)
        self.seed = seed
        self.last_behavior: Optional[str] = None
        self._prev_probs: Optional[List[float]] = None
        self._prev_scenario: Optional[str] = None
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

                path = self.cfg.sampling.get("mlp_weights", "out/mlp_policy.npz")
                return MLPPolicy(Path(path))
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
        logits, probs, allowed = score_features(cfg, self.backend, feats, inp.tool_available)
        idx = sampler.sample(probs, self.rng)
        behavior = order[idx]

        style = self.affect_model.style_modifiers(self.affect_state)

        alerts = self._check_invariants(probs, traits, allowed)
        jump = 0.0
        if self._prev_probs is not None:
            jump = sampler.tvd(self._prev_probs, probs)
            threshold = float(sampling.get("jump_alert_tvd", 0.6))
            # Only call it a jump inside the same scenario: moving from
            # small-talk to a distress disclosure *should* move the distribution.
            if jump > threshold and inp.scenario == self._prev_scenario:
                alerts.append(f"behavior_jump(tvd={jump:.3f})")

        audit_id = f"{self.run_id}-{self.turn:05d}-{uuid.uuid4().hex[:6]}"
        record = {
            "audit_id": audit_id,
            "timestamp": _now(),
            "turn": inp.turn,
            "scenario": inp.scenario,
            "scenario_label": scenario_spec.get("label", inp.scenario),
            "context_summary": inp.context_summary if cfg.audit_cfg.get("include_context_summary", True) else "",
            "events": [{"type": e.type, "intensity": e.intensity} for e in inp.events],
            "tool_available": inp.tool_available,
            "policy": self.backend.name,
            "traits": traits,
            "affect": self.affect_state.as_dict(),
            "affect_features": dict(zip(affect_names, [round(x, 6) for x in affect_vec])),
            "logits": {b: round(float(z), 6) for b, z in zip(order, logits)},
            "probs": {b: round(float(p), 8) for b, p in zip(order, probs)},
            "allowed": [b for b, ok in zip(order, allowed) if ok],
            "masked": [b for b, ok in zip(order, allowed) if not ok],
            "sampled": behavior,
            "sampled_index": idx,
            "prev_behavior": self.last_behavior,
            "jump_tvd": round(jump, 6),
            "style": style,
            "affect_label": self.affect_model.describe(self.affect_state),
            "alerts": alerts,
        }
        self.audit.write(record)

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
            scenario=inp.scenario,
            policy=self.backend.name,
            audit_id=audit_id,
            timestamp=record["timestamp"],
            turn=inp.turn,
            alerts=tuple(alerts),
        )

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
        }
