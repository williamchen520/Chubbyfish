"""Shared memory-admission decision used by the engine and HTTP API."""

from __future__ import annotations

from typing import Any, Dict, Optional

from . import salience
from .memory import is_memorable, memory_importance


def evaluate(
    memory,
    session_id: str,
    text: str,
    scenario: str,
    affect_intensity: float,
    cfg,
    rng,
) -> Dict[str, Any]:
    """Return store/decision/evidence/duplicate for one candidate fact.

    The caller owns the write. Keeping admission pure makes `/v1/memory/admit`
    and `PersonalityEngine.step` use exactly the same rules.
    """
    admission_cfg = dict(cfg.memory_cfg.get("admission", {}))
    result: Dict[str, Any] = {
        "eligible": False,
        "store": False,
        "admission": None,
        "duplicate": None,
        "evidence": None,
        "forced_reason": None,
        "text": text,
    }
    if not memory or not text or not is_memorable(text):
        return result

    result["eligible"] = True
    forced_reason = None
    if "记住" in text or "别忘" in text:
        forced_reason = "explicit_remember"
    elif memory_importance(text) >= 9:
        forced_reason = "boundary_contract"
    elif any(cue in text for cue in ("答应", "承诺", "保证", "说好", "约定")):
        forced_reason = "promise_contract"
    result["forced_reason"] = forced_reason

    similarity, repeats = memory.recent_stats(
        session_id, text, int(admission_cfg.get("repeat_window", 5))
    )
    evidence = {
        "explicit_remember": forced_reason == "explicit_remember",
        "repeat_count": repeats,
        "affect_intensity": max(0.0, min(1.0, float(affect_intensity))),
        "is_preference_or_commit": bool(forced_reason) or memory_importance(text) >= 7,
        "novelty": 1.0 if repeats == 0 else round(1.0 - similarity, 4),
        "is_trivial": (
            not forced_reason
            and memory_importance(text) < 7
            and scenario in admission_cfg.get("trivial_scenarios", [])
            and len(text) < 30
        ),
    }
    result["evidence"] = evidence

    if admission_cfg.get("enabled", False):
        store, record = salience.decide(
            evidence, admission_cfg, rng, forced_reason=forced_reason
        )
        result["store"] = store
        result["admission"] = record
    else:
        result["store"] = True

    if result["store"]:
        duplicate = memory.find_duplicate(
            session_id,
            text,
            float(admission_cfg.get("novelty_threshold", 0.85)),
            int(admission_cfg.get("repeat_window", 5)),
        )
        result["duplicate"] = duplicate
        if duplicate is not None and result["admission"] is not None:
            result["admission"]["duplicate_of"] = duplicate.get("turn")
    return result
