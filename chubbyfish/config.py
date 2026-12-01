"""Configuration loading, merging and validation.

Two external files make up a runnable configuration:

* ``contracts/behavior_codemap.json`` - the *shared* contract: behaviour pool,
  scenario -> base-logit table, trait/affect modulation matrices, emotion
  dynamics, sampling and audit settings.
* ``contracts/personalities/<id>.json`` - the *character*: identity, OCEAN
  provenance, the five trait values, hard bounds, optional slow drift, and an
  ``overrides`` block for per-character temper.

Nothing in code hard-codes weights: this module only knows how to read them.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import schema
from .types import BEHAVIORS, TRAITS, EmotionEvent


class ConfigError(ValueError):
    """Raised when a configuration file is missing, malformed or inconsistent."""


def _deep_merge(base: Dict[str, Any], overlay: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def canonical_hash(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def contracts_dir() -> Path:
    env = os.environ.get("CHUBBYFISH_CONTRACTS")
    if env:
        return Path(env)
    return Path(__file__).resolve().parent.parent / "contracts"


def _read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"config file not found: {path}")
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: top-level JSON value must be an object")
    return data


@dataclass
class Config:
    """Validated, merged, immutable-by-convention configuration."""

    raw: Dict[str, Any]
    codemap_path: Path
    personality_path: Path
    digest: str

    # -- identity ---------------------------------------------------------
    @property
    def personality_id(self) -> str:
        return self.raw["personality"]["id"]

    @property
    def personality_label(self) -> str:
        return self.raw["personality"].get("label", self.personality_id)

    @property
    def display_name(self) -> str:
        return self.raw["personality"].get("display_name", self.personality_label)

    @property
    def profile(self) -> Dict[str, Any]:
        value = self.raw["personality"].get("profile", {})
        return value if isinstance(value, dict) else {}

    @property
    def codemap_version(self) -> str:
        return self.raw.get("codemap_version", "0")

    # -- pools ------------------------------------------------------------
    @property
    def behaviors(self) -> Tuple[str, ...]:
        return tuple(self.raw["behaviors"]["order"])

    @property
    def n_behaviors(self) -> int:
        return len(self.behaviors)

    @property
    def scenarios(self) -> Dict[str, Any]:
        return self.raw["scenarios"]

    @property
    def scenario_ids(self) -> Tuple[str, ...]:
        return tuple(self.scenarios.keys())

    def behavior_index(self, name: str) -> int:
        return self.behaviors.index(name)

    # -- personality ------------------------------------------------------
    @property
    def ocean(self) -> Dict[str, float]:
        return dict(self.raw["personality"].get("ocean", {}))

    def initial_traits(self) -> Dict[str, float]:
        return {k: float(v) for k, v in self.raw["personality"]["traits"].items()}

    def bounds(self) -> Dict[str, Tuple[float, float]]:
        b = self.raw["personality"].get("bounds", {})
        return {k: (float(v[0]), float(v[1])) for k, v in b.items()}

    @property
    def drift(self) -> Dict[str, Any]:
        return self.raw["personality"].get("drift", {"enabled": False})

    # -- dynamics ---------------------------------------------------------
    @property
    def affect_cfg(self) -> Dict[str, Any]:
        return self.raw["affect"]

    @property
    def modulation(self) -> Dict[str, Any]:
        return self.raw["modulation"]

    @property
    def sampling(self) -> Dict[str, Any]:
        return self.raw["sampling"]

    @property
    def audit_cfg(self) -> Dict[str, Any]:
        return self.raw.get("audit", {"enabled": False})

    @property
    def routing(self) -> Dict[str, Any]:
        return self.raw.get("routing", {"rules": [], "default": "casual_chat"})

    @property
    def temporal_cfg(self) -> Dict[str, Any]:
        return self.raw.get("temporal", {"seconds_per_turn": 60.0})

    @property
    def adaptive_cfg(self) -> Dict[str, Any]:
        return self.raw.get("adaptive", {"enabled": False})

    @property
    def appraisal_cfg(self) -> Dict[str, Any]:
        return self.raw.get("appraisal", {"enabled": False, "tendency_gain": 0.6, "sequence_enabled": True})

    @property
    def prospect_cfg(self) -> Dict[str, Any]:
        return self.raw.get("prospect", {"enabled": False, "loss_aversion": 1.5})

    @property
    def temperature_schedule_cfg(self) -> Dict[str, Any]:
        return self.raw.get("temperature_schedule", {"enabled": True})

    @property
    def goal_cfg(self) -> Dict[str, Any]:
        return self.raw.get("goals", {"enabled": False, "gain": 0.35, "smoothing": 0.6})

    @property
    def uncertainty_cfg(self) -> Dict[str, Any]:
        return self.raw.get("uncertainty", {"enabled": True, "temperature": 0.25})

    @property
    def visual_cfg(self) -> Dict[str, Any]:
        return self.raw.get("visual", {"enabled": True, "max_queue": 3, "duration_scale": 1.0})

    @property
    def guard_cfg(self) -> Dict[str, Any]:
        return self.raw.get("guards", {"hostility_boundary": {"enabled": True}})

    @property
    def memory_cfg(self) -> Dict[str, Any]:
        return self.raw.get("memory", {"activation": {"enabled": False}})

    # -- lookups ----------------------------------------------------------
    def scenario(self, name: str) -> Dict[str, Any]:
        try:
            return self.scenarios[name]
        except KeyError as exc:
            raise ConfigError(
                f"unknown scenario {name!r}; known: {', '.join(self.scenario_ids)}"
            ) from exc

    def event_types(self) -> Tuple[str, ...]:
        return tuple(self.affect_cfg["events"].keys())

    def resolve_event(self, event: EmotionEvent) -> Tuple[float, float]:
        try:
            spec = self.affect_cfg["events"][event.type]
        except KeyError as exc:
            raise ConfigError(
                f"unknown emotion event {event.type!r}; known: {', '.join(self.event_types())}"
            ) from exc
        return float(spec["valence"]), float(spec["arousal"])


def derive_traits_from_ocean(
    ocean: Dict[str, float], mapping: Dict[str, Dict[str, float]]
) -> Dict[str, float]:
    """Map OCEAN -> the five Chubbyfish (CF-5) traits.

    Positive weights multiply the trait; negative weights multiply ``1 - trait``
    (i.e. an inverse contribution).  Leftover mass is filled with 0.5 so every
    output is a convex combination and therefore stays in [0, 1].
    """
    derived: Dict[str, float] = {}
    for target in TRAITS:
        spec = mapping.get(target, {})
        total = 0.0
        mass = 0.0
        for key, weight in spec.items():
            if key not in ocean:
                raise ConfigError(f"ocean_to_cf5 references unknown OCEAN trait {key!r}")
            x = float(ocean[key])
            mass += abs(float(weight))
            total += float(weight) * x if weight >= 0 else abs(float(weight)) * (1.0 - x)
        remainder = max(0.0, 1.0 - mass)
        derived[target] = round(min(1.0, max(0.0, total + remainder * 0.5)), 6)
    return derived


def load_config(
    personality: str | Path,
    codemap: Optional[str | Path] = None,
    validate: bool = True,
) -> Config:
    """Load a character file and merge it over the shared codemap."""
    cdir = contracts_dir()
    codemap_path = Path(codemap) if codemap else cdir / "behavior_codemap.json"
    personality_path = Path(personality)
    if not personality_path.is_absolute() and not personality_path.exists():
        candidate = cdir / "personalities" / personality_path.name
        if candidate.exists():
            personality_path = candidate

    base = _read_json(codemap_path)
    character = _read_json(personality_path)

    overrides = character.pop("overrides", None) or {}
    merged = _deep_merge(base, overrides)
    merged["personality"] = character

    if "traits" not in merged["personality"]:
        ocean = merged["personality"].get("ocean")
        if not ocean:
            raise ConfigError("personality needs either 'traits' or 'ocean'")
        mapping = merged.get("ocean_to_cf5")
        if not mapping:
            raise ConfigError("ocean given but codemap has no 'ocean_to_cf5' mapping")
        merged["personality"]["traits"] = derive_traits_from_ocean(ocean, mapping)

    cfg = Config(
        raw=merged,
        codemap_path=codemap_path,
        personality_path=personality_path,
        digest=canonical_hash(_strip_paths(merged)),
    )

    if validate:
        schema_path = cdir / "config.schema.json"
        if schema_path.exists():
            errors = schema.validate(merged, _read_json(schema_path))
            if errors:
                raise ConfigError("config failed schema validation:\n  " + "\n  ".join(errors))
        _consistency_check(cfg)
    return cfg


def _strip_paths(obj: Any) -> Any:
    """Exclude machine-specific paths from the config digest."""
    if isinstance(obj, dict):
        return {k: _strip_paths(v) for k, v in obj.items() if k not in ("path", "out_dir")}
    if isinstance(obj, list):
        return [_strip_paths(v) for v in obj]
    return obj


def _consistency_check(cfg: Config) -> None:
    errors: List[str] = []
    order = cfg.behaviors
    if len(set(order)) != len(order):
        errors.append("behaviors.order contains duplicates")
    missing = [b for b in BEHAVIORS if b not in order]
    if missing:
        errors.append(f"behaviors.order missing canonical ids: {missing}")

    for trait in TRAITS:
        if trait not in cfg.initial_traits():
            errors.append(f"personality.traits missing {trait!r}")

    bounds = cfg.bounds()
    for trait, value in cfg.initial_traits().items():
        if not 0.0 <= value <= 1.0:
            errors.append(f"trait {trait}={value} outside [0,1]")
        if trait in bounds:
            lo, hi = bounds[trait]
            if lo > hi:
                errors.append(f"bounds for {trait} are inverted: {lo} > {hi}")
            if not lo <= value <= hi:
                errors.append(f"trait {trait}={value} outside its hard bounds [{lo},{hi}]")
    for trait, (lo, hi) in bounds.items():
        if not (0.0 <= lo <= 1.0 and 0.0 <= hi <= 1.0):
            errors.append(f"bounds for {trait} must be within [0,1]")

    for name, spec in cfg.scenarios.items():
        logits = spec.get("base_logits", {})
        for b in logits:
            if b not in order:
                errors.append(f"scenario {name!r}: base_logits references unknown behaviour {b!r}")
        for b in order:
            if b not in logits:
                errors.append(f"scenario {name!r}: missing base_logit for {b!r}")

    mod = cfg.modulation.get("trait_matrix", {})
    for trait, row in mod.items():
        if trait not in TRAITS:
            errors.append(f"trait_matrix has unknown trait {trait!r}")
        for b in row:
            if b not in order:
                errors.append(f"trait_matrix[{trait}] has unknown behaviour {b!r}")

    aff = cfg.affect_cfg
    for key in ("reference", "half_life_turns", "attack_gain", "max_abs_delta", "events"):
        if key not in aff:
            errors.append(f"affect.{key} missing")
    for event, spec in aff.get("events", {}).items():
        for k in ("valence", "arousal"):
            if k not in spec:
                errors.append(f"affect.events[{event}] missing {k}")

    floor = cfg.sampling.get("prob_floor", 0.0)
    if not 0.0 <= floor < 1.0 / max(1, len(order)):
        errors.append(f"sampling.prob_floor={floor} must be in [0, 1/|B|)")

    routing = cfg.raw.get("routing")
    if routing is not None:
        for rule in routing.get("rules", []):
            if rule.get("scenario") not in cfg.scenarios:
                errors.append(f"routing rule {rule.get('id')!r} points at unknown scenario {rule.get('scenario')!r}")
            if not rule.get("patterns"):
                errors.append(f"routing rule {rule.get('id')!r} has no patterns")
        if routing.get("default") not in cfg.scenarios:
            errors.append(f"routing.default={routing.get('default')!r} is not a known scenario")

    adaptive = cfg.raw.get("adaptive")
    if adaptive:
        states = adaptive.get("states", {})
        for name, spec in states.items():
            bounds = spec.get("bounds", [0, 1])
            if len(bounds) != 2 or float(bounds[0]) > float(bounds[1]):
                errors.append(f"adaptive.states[{name}] has invalid bounds {bounds}")
            elif not float(bounds[0]) <= float(spec.get("init", 0)) <= float(bounds[1]):
                errors.append(f"adaptive.states[{name}].init outside bounds")
        for name, row in adaptive.get("feedback_weights", {}).items():
            if name not in states:
                errors.append(f"adaptive.feedback_weights references unknown state {name!r}")
        for name, row in adaptive.get("state_matrix", {}).items():
            if name not in states:
                errors.append(f"adaptive.state_matrix references unknown state {name!r}")
            for behavior in row:
                if behavior not in order:
                    errors.append(f"adaptive.state_matrix[{name}] references unknown behaviour {behavior!r}")
        for mode, spec in adaptive.get("modes", {}).items():
            for trait, row in spec.get("delta", {}).items():
                if trait not in TRAITS:
                    errors.append(f"adaptive.modes[{mode}].delta has unknown trait {trait!r}")
                for behavior in row:
                    if behavior not in order:
                        errors.append(f"adaptive.modes[{mode}].delta has unknown behaviour {behavior!r}")
        weights = adaptive.get("weights") or {}
        active = adaptive.get("active_weights")
        if weights and active and active not in weights:
            errors.append(f"adaptive.active_weights={active!r} is not one of {sorted(weights)}")
        for name, entry in weights.items():
            for state, row in (entry.get("feedback") or {}).items():
                if state not in states:
                    errors.append(f"adaptive.weights[{name}] references unknown state {state!r}")
                for channel in row:
                    if channel not in ("explicit", "task", "text"):
                        errors.append(f"adaptive.weights[{name}] has unknown channel {channel!r}")

    if errors:
        raise ConfigError("config inconsistent:\n  " + "\n  ".join(errors))
