"""Adaptive personality layer: bounded states, feedback, modes, forgetting.

The base trait vector stays fixed; this layer adds what the design calls a
"person": six relationship states that move inside bounds, three feedback
channels with different weights, and mode switches that change the weight
matrix W (not the traits) under stress or intimacy.

Everything here is deterministic given the seed and the feedback sequence, and
every transition is recorded for audit.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .types import TRAITS

OPS = {
    "lt": lambda a, b: a < b,
    "gt": lambda a, b: a > b,
    "le": lambda a, b: a <= b,
    "ge": lambda a, b: a >= b,
}


def _clamp(value: float, bounds: List[float]) -> float:
    return max(float(bounds[0]), min(float(bounds[1]), float(value)))


class AdaptiveModel:
    def __init__(self, cfg: Dict[str, Any], traits: Dict[str, float],
                 weights_key: Optional[str] = None) -> None:
        self.cfg = cfg
        self.traits = dict(traits)
        self.states_cfg: Dict[str, Dict[str, Any]] = cfg["states"]
        self.states = {name: float(spec.get("init", 0.5)) for name, spec in self.states_cfg.items()}
        self.setpoints = {name: float(spec.get("setpoint", spec.get("init", 0.5)))
                          for name, spec in self.states_cfg.items()}
        self.initial_setpoints = dict(self.setpoints)
        self.peaks = dict(self.states)

        weights = cfg.get("weights") or {}
        requested = weights_key or cfg.get("active_weights")
        if weights:
            if requested not in weights:
                requested = "policy" if "policy" in weights else "model"
            entry = weights[requested]
            self.weights = entry["feedback"]
            self.weights_version = str(entry.get("version", "unversioned"))
            self.weights_source = str(entry.get("source", ""))
            self.weights_key = requested
        else:
            self.weights = cfg["feedback_weights"]
            self.weights_version = "codemap"
            self.weights_source = "codemap"
            self.weights_key = "codemap"
        self.modes: Dict[str, Dict[str, Any]] = cfg["modes"]
        self.modes: Dict[str, Dict[str, Any]] = cfg["modes"]
        self.gain = float(cfg.get("gain", 0.12))
        self.text_smoothing = float(cfg.get("text_smoothing", 0.5))
        self.shift_rate = float(cfg.get("setpoint_shift_rate", 0.25))
        self.shift_limit = float(cfg.get("setpoint_shift_limit", 0.15))
        self.text_ema = 0.0
        self.mode = "normal"
        self.mode_age = 0
        self.cooldown = 0
        self.candidate: Optional[str] = None
        self.candidate_count = 0
        self.exit_count = 0
        self.last_transition: Optional[Dict[str, Any]] = None

    # -- state updates -----------------------------------------------------
    def _condition(self, spec: Dict[str, Any]) -> bool:
        op = OPS.get(spec.get("op", "lt"))
        if op is None:
            return False
        return bool(op(self.states[spec["state"]], float(spec["value"])))

    def _conditions_hold(self, specs: List[Dict[str, Any]]) -> bool:
        return all(self._condition(spec) for spec in specs)

    def observe(self, feedback: Optional[Dict[str, float]] = None, dt: float = 1.0) -> None:
        feedback = feedback or {}
        text = float(feedback.get("text", 0.0))
        self.text_ema = self.text_smoothing * self.text_ema + (1 - self.text_smoothing) * text
        channels = {
            "explicit": float(feedback.get("explicit", 0.0)),
            "task": float(feedback.get("task", 0.0)),
            "text": self.text_ema,
        }
        for name, spec in self.states_cfg.items():
            row = self.weights.get(name, {})
            drive = sum(float(row.get(channel, 0.0)) * value for channel, value in channels.items())
            half_life = float(spec.get("half_life", 8.0))
            decay = 1.0 - 0.5 ** (max(dt, 0.0) / half_life)
            value = self.states[name] + self.gain * drive - decay * (self.states[name] - self.setpoints[name])
            self.states[name] = _clamp(value, spec.get("bounds", [0.0, 1.0]))
            if abs(self.states[name] - self.setpoints[name]) > abs(self.peaks[name] - self.setpoints[name]):
                self.peaks[name] = self.states[name]
        self._update_mode()

    # -- mode machine ------------------------------------------------------
    def _enter_mode(self, name: str) -> None:
        previous = self.mode
        self.mode = name
        self.mode_age = 0
        self.candidate = None
        self.candidate_count = 0
        self.exit_count = 0
        self.last_transition = {"from": previous, "to": name, "turn_mode_age": 0, "states": dict(self.states)}

    def _exit_mode(self) -> None:
        previous = self.mode
        spec = self.modes[previous]
        shift_state = spec.get("shift_state")
        if shift_state and shift_state in self.setpoints:
            delta = self.shift_rate * (self.peaks.get(shift_state, self.states[shift_state]) - self.setpoints[shift_state])
            limit = self.shift_limit
            lo = self.initial_setpoints[shift_state] - limit
            hi = self.initial_setpoints[shift_state] + limit
            self.setpoints[shift_state] = max(lo, min(hi, self.setpoints[shift_state] + delta))
        self.mode = "normal"
        self.mode_age = 0
        self.cooldown = int(spec.get("cooldown", 0))
        self.exit_count = 0
        self.candidate = None
        self.candidate_count = 0
        self.last_transition = {"from": previous, "to": "normal", "cooldown": self.cooldown, "states": dict(self.states)}

    def _update_mode(self) -> None:
        if self.cooldown > 0:
            self.cooldown -= 1
            return
        self.mode_age += 1
        if self.mode != "normal":
            spec = self.modes[self.mode]
            if self._conditions_hold(spec.get("exit", [])):
                self.exit_count += 1
                if self.exit_count >= int(spec.get("exit_turns", 2)):
                    self._exit_mode()
            else:
                self.exit_count = 0
            return

        ordered = sorted(
            ((name, spec) for name, spec in self.modes.items() if name != "normal"),
            key=lambda item: int(item[1].get("priority", 99)),
        )
        matched = None
        for name, spec in ordered:
            if self._conditions_hold(spec.get("enter", [])):
                matched = name
                break
        if matched is None:
            self.candidate = None
            self.candidate_count = 0
            return
        if matched == self.candidate:
            self.candidate_count += 1
        else:
            self.candidate = matched
            self.candidate_count = 1
        if self.candidate_count >= int(self.modes[matched].get("enter_turns", 2)):
            self._enter_mode(matched)

    # -- behaviour ---------------------------------------------------------
    def logit_delta(self) -> Dict[str, float]:
        delta: Dict[str, float] = {}
        for state, row in self.cfg.get("state_matrix", {}).items():
            deviation = self.states[state] - self.setpoints[state]
            for behavior, weight in row.items():
                delta[behavior] = delta.get(behavior, 0.0) + float(weight) * deviation
        spec = self.modes.get(self.mode, {})
        for trait, row in spec.get("delta", {}).items():
            centered = float(self.traits.get(trait, 0.5)) - 0.5
            for behavior, weight in row.items():
                delta[behavior] = delta.get(behavior, 0.0) + float(weight) * centered
        return delta

    def logit_delta_mixed(self, mode_probs: Dict[str, float]) -> Dict[str, float]:
        """Observation-only soft mixture of mode deltas.

        The hard `mode` still drives sampling; this returns what the delta
        would be if the posterior were mixed, for audit comparison.
        """
        delta: Dict[str, float] = {}
        for state, row in self.cfg.get("state_matrix", {}).items():
            deviation = self.states[state] - self.setpoints[state]
            for behavior, weight in row.items():
                delta[behavior] = delta.get(behavior, 0.0) + float(weight) * deviation
        for mode, probability in mode_probs.items():
            spec = self.modes.get(mode, {})
            for trait, row in spec.get("delta", {}).items():
                centered = float(self.traits.get(trait, 0.5)) - 0.5
                for behavior, weight in row.items():
                    delta[behavior] = (
                        delta.get(behavior, 0.0)
                        + float(probability) * float(weight) * centered
                    )
        return delta

    # -- persistence -------------------------------------------------------
    def export_state(self) -> Dict[str, Any]:
        return {
            "states": dict(self.states),
            "setpoints": dict(self.setpoints),
            "peaks": dict(self.peaks),
            "mode": self.mode,
            "cooldown": self.cooldown,
            "text_ema": self.text_ema,
            "mode_age": self.mode_age,
            "candidate": self.candidate,
            "candidate_count": self.candidate_count,
            "exit_count": self.exit_count,
        }

    def restore_state(self, state: Dict[str, Any]) -> None:
        for name, value in (state.get("states") or {}).items():
            if name in self.states:
                self.states[name] = _clamp(float(value), self.states_cfg[name].get("bounds", [0.0, 1.0]))
        for name, value in (state.get("setpoints") or {}).items():
            if name in self.setpoints:
                self.setpoints[name] = float(value)
        for name, value in (state.get("peaks") or {}).items():
            if name in self.peaks:
                self.peaks[name] = float(value)
        self.mode = state.get("mode", "normal")
        self.cooldown = int(state.get("cooldown", 0))
        self.text_ema = float(state.get("text_ema", 0.0))
        self.mode_age = int(state.get("mode_age", 0))
        self.candidate = state.get("candidate")
        self.candidate_count = int(state.get("candidate_count", 0))
        self.exit_count = int(state.get("exit_count", 0))

    def describe(self) -> Dict[str, Any]:
        return {
            "mode": self.mode,
            "cooldown": self.cooldown,
            "states": {k: round(v, 4) for k, v in self.states.items()},
            "setpoints": {k: round(v, 4) for k, v in self.setpoints.items()},
            "weights_key": self.weights_key,
            "weights_version": self.weights_version,
            "weights_source": self.weights_source,
        }
