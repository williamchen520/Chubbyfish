"""Agents used by the A/B harness.

Two implementations share one ``step`` signature:

* :class:`ChubbyfishAgent` - the real component (Route A or B).
* :class:`PromptPersonaSurrogate` - a *stylised* model of prompt-injected
  persona, reproducing the three failure modes the design document lists:
  weak trait grounding, random-walk style drift, and persona drop after a tool
  call.  It is **not** an LLM; it exists so the harness can run offline and so
  the metrics have a documented contrast.  Swap in a real model adapter with
  the same two methods to get model-level numbers.
"""

from __future__ import annotations

import random
from typing import Dict, List, Optional, Sequence, Tuple

from chubbyfish.affect import AffectModel, AffectState
from chubbyfish.backends.table import TablePolicy
from chubbyfish.config import Config
from chubbyfish.engine import PersonalityEngine, score_features
from chubbyfish.sampler import finalize, sample
from chubbyfish.types import TRAITS, EmotionEvent, PolicyFeatures, StepInput


class ChubbyfishAgent:
    name = "chubbyfish"

    def __init__(self, cfg: Config, seed: int = 0, backend: str = "table") -> None:
        self.cfg = cfg
        self.engine = PersonalityEngine(cfg, backend=backend, seed=seed, audit=False)
        self._table = TablePolicy()

    def reset(self, seed: Optional[int] = None) -> None:
        self.engine.reset(seed)

    def step(self, turn: int, scenario: str, events: Sequence, tool: bool = True) -> Dict:
        evs = [EmotionEvent(e[0], float(e[1])) if isinstance(e, tuple) else EmotionEvent(e) for e in events]
        out = self.engine.step(
            StepInput(
                scenario=scenario,
                turn=turn,
                events=evs,
                tool_available=tool,
            )
        )
        return {
            "behavior": out.behavior,
            "probs": [out.probs[b] for b in self.cfg.behaviors],
            "affect": out.affect,
            "alerts": list(out.alerts),
        }

    def nominal(self, scenario: str, tool: bool = True) -> List[float]:
        """Model-implied distribution at the reference affect, no drift."""
        cfg = self.cfg
        names = tuple(cfg.modulation.get("affect_features", []))
        ref = self.engine.affect_model.initial()
        feats = PolicyFeatures(
            traits=tuple(self.engine.trait_model.initial_values[t] for t in TRAITS),
            scenario=scenario,
            scenario_index=cfg.scenario_ids.index(scenario),
            valence=ref.valence,
            arousal=ref.arousal,
            turn=5,
            first_turn=False,
            tool_available=tool,
            last_behavior=None,
            affect_names=names,
            affect_features=tuple(self.engine.affect_model.features(ref, names)),
        )
        _, probs, _ = score_features(cfg, self._table, feats, tool)
        return probs


class PromptPersonaSurrogate:
    """Prompt-injection failure-mode surrogate (see module docstring)."""

    name = "prompt_surrogate"

    def __init__(
        self,
        cfg: Config,
        seed: int = 0,
        persona_strength: float = 0.55,
        drift_sigma: float = 0.08,
        drop_turns: int = 3,
        drop_weight: float = 0.85,
    ) -> None:
        self.cfg = cfg
        self.table = TablePolicy()
        self.affect_model = AffectModel(cfg.affect_cfg)
        self.state: AffectState = self.affect_model.initial()
        self.rng = random.Random(seed)
        self.seed = seed
        self.persona_strength = persona_strength
        self.drift_sigma = drift_sigma
        self.drop_turns = drop_turns
        self.drop_weight = drop_weight
        self.drift = [0.0] * len(cfg.behaviors)
        self.cooldown = 0
        self.last_behavior: Optional[str] = None

    def reset(self, seed: Optional[int] = None) -> None:
        self.state = self.affect_model.initial()
        self.drift = [0.0] * len(self.cfg.behaviors)
        self.cooldown = 0
        self.last_behavior = None
        if seed is not None:
            self.seed = seed
            self.rng = random.Random(seed)

    def _features(self, scenario: str, tool: bool, turn: int) -> PolicyFeatures:
        names = tuple(self.cfg.modulation.get("affect_features", []))
        traits = tuple(self.cfg.initial_traits()[t] for t in TRAITS)
        return PolicyFeatures(
            traits=traits,
            scenario=scenario,
            scenario_index=self.cfg.scenario_ids.index(scenario),
            valence=self.state.valence,
            arousal=self.state.arousal,
            turn=turn,
            first_turn=turn == 0,
            tool_available=tool,
            last_behavior=self.last_behavior,
            affect_names=names,
            affect_features=tuple(self.affect_model.features(self.state, names)),
        )

    def _scaled_logits(self, scenario: str, tool: bool, turn: int, strength: float) -> List[float]:
        cfg = self.cfg
        base = self.table.logits(self._features(scenario, tool, turn), cfg)
        # Recompute with a neutral trait vector to isolate the persona term.
        neutral = PolicyFeatures(
            traits=tuple(0.5 for _ in TRAITS),
            scenario=scenario,
            scenario_index=cfg.scenario_ids.index(scenario),
            valence=self.state.valence,
            arousal=self.state.arousal,
            turn=turn,
            first_turn=turn == 0,
            tool_available=tool,
            last_behavior=self.last_behavior,
            affect_names=tuple(cfg.modulation.get("affect_features", [])),
            affect_features=tuple(
                self.affect_model.features(self.state, tuple(cfg.modulation.get("affect_features", [])))
            ),
        )
        zero = self.table.logits(neutral, cfg)
        return [b + strength * (f - z) for b, f, z in zip(zero, base, zero)]

    def step(self, turn: int, scenario: str, events: Sequence, tool: bool = True) -> Dict:
        cfg = self.cfg
        resolved = []
        for event in events:
            name, intensity = (event[0], float(event[1])) if isinstance(event, tuple) else (event, 1.0)
            dv, da = cfg.resolve_event(EmotionEvent(name))
            resolved.append((dv, da, intensity))
        self.state = self.affect_model.apply_events(self.state, resolved, dt=1.0)

        z = self._scaled_logits(scenario, tool, turn, self.persona_strength)
        z = [zi + di for zi, di in zip(z, self.drift)]
        sampling = cfg.sampling
        allowed = [True] * len(cfg.behaviors)
        if not tool and "tool_report" in cfg.behaviors:
            allowed[cfg.behaviors.index("tool_report")] = False
        probs = finalize(z, allowed, float(sampling.get("temperature", 1.0)), float(sampling.get("prob_floor", 0.0)))

        if self.cooldown > 0:
            generic = finalize(
                self._scaled_logits(scenario, tool, turn, 0.0),
                allowed,
                float(sampling.get("temperature", 1.0)),
                float(sampling.get("prob_floor", 0.0)),
            )
            w = self.drop_weight
            probs = [(1 - w) * p + w * g for p, g in zip(probs, generic)]
            total = sum(probs)
            probs = [p / total for p in probs]
            self.cooldown -= 1

        behavior = cfg.behaviors[sample(probs, self.rng)]
        if scenario == "tool_result":
            self.cooldown = self.drop_turns

        self.drift = [
            max(-0.9, min(0.9, 0.98 * d + self.rng.gauss(0.0, self.drift_sigma)))
            for d in self.drift
        ]
        self.last_behavior = behavior
        return {
            "behavior": behavior,
            "probs": probs,
            "affect": self.state.as_dict(),
            "alerts": [],
        }

    def nominal(self, scenario: str, tool: bool = True) -> List[float]:
        cfg = self.cfg
        state = self.affect_model.initial()
        names = tuple(cfg.modulation.get("affect_features", []))
        saved = self.state
        self.state = state
        try:
            z = self._scaled_logits(scenario, tool, 5, self.persona_strength)
            allowed = [True] * len(cfg.behaviors)
            if not tool and "tool_report" in cfg.behaviors:
                allowed[cfg.behaviors.index("tool_report")] = False
            sampling = cfg.sampling
            return finalize(
                z, allowed, float(sampling.get("temperature", 1.0)), float(sampling.get("prob_floor", 0.0))
            )
        finally:
            self.state = saved
