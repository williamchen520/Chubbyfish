"""Chubbyfish: an auditable, pluggable personality policy component.

Public surface::

    from chubbyfish import PersonalityEngine, StepInput, EmotionEvent

    engine = PersonalityEngine.from_config("contracts/personalities/chubby_calm.json")
    out = engine.step(StepInput(scenario="user_distress", events=[EmotionEvent("user_distress")]))
    out.behavior  # -> "soothe"

The LLM is *downstream* of this component and only realises ``out.behavior``.
"""

from __future__ import annotations

from .config import Config, ConfigError, derive_traits_from_ocean, load_config
from .engine import EngineError, PersonalityEngine
from .router import Route, ScenarioRouter
from .types import BEHAVIORS, TRAITS, EmotionEvent, PolicyFeatures, StepInput, StepOutput

__version__ = "0.12.0"

__all__ = [
    "Config",
    "ConfigError",
    "EngineError",
    "PersonalityEngine",
    "Route",
    "ScenarioRouter",
    "StepInput",
    "StepOutput",
    "EmotionEvent",
    "PolicyFeatures",
    "BEHAVIORS",
    "TRAITS",
    "load_config",
    "derive_traits_from_ocean",
    "__version__",
]
