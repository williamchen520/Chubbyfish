"""Minimal interoceptive body state (M4).

This is a functional energy/sleep/tension budget, not a physiological
measurement.  It gives affect and expression a bodily source: low energy can
shorten replies, sleep debt can lower patience, tension can raise caution.

The body only advances with real elapsed time.  It never invents sleep or pain;
sleep/wake and symptom changes are explicit API actions.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any, Dict, Optional


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def empty(personality: str) -> Dict[str, Any]:
    return {
        "version": 1,
        "personality": personality,
        "energy": 0.72,
        "sleep_debt": 0.18,
        "tension": 0.20,
        "pain": 0.0,
        "asleep": False,
        "last_sleep_at": None,
        "updated_at": _now(),
    }


def normalize(raw: Optional[Dict[str, Any]], personality: str) -> Dict[str, Any]:
    base = empty(personality)
    if not isinstance(raw, dict):
        return base
    for key in ("energy", "sleep_debt", "tension", "pain"):
        try:
            base[key] = round(_clamp(float(raw.get(key, base[key]))), 6)
        except (TypeError, ValueError):
            pass
    base["asleep"] = bool(raw.get("asleep", False))
    base["last_sleep_at"] = raw.get("last_sleep_at")
    base["updated_at"] = raw.get("updated_at") or base["updated_at"]
    return base


def advance(
    state: Dict[str, Any],
    elapsed_seconds: float,
    *,
    local_hour: Optional[float] = None,
    max_hours: float = 72.0,
) -> Dict[str, Any]:
    """Advance energy/sleep/tension by real elapsed time."""
    hours = min(max(0.0, float(elapsed_seconds)) / 3600.0, max_hours)
    if hours <= 0:
        return dict(state)
    out = dict(state)
    asleep = bool(out.get("asleep"))
    if asleep:
        out["energy"] = _clamp(float(out.get("energy", 0.5)) + hours * 0.16)
        out["sleep_debt"] = _clamp(float(out.get("sleep_debt", 0.5)) - hours * 0.12)
    else:
        out["energy"] = _clamp(float(out.get("energy", 0.5)) - hours * 0.045)
        out["sleep_debt"] = _clamp(float(out.get("sleep_debt", 0.5)) + hours * 0.035)
    # Tension relaxes with an approximately 2-hour half-life.
    out["tension"] = _clamp(float(out.get("tension", 0.0)) * (0.5 ** (hours / 2.0)))
    out["pain"] = _clamp(float(out.get("pain", 0.0)) * (0.5 ** (hours / 6.0)))
    out["updated_at"] = _now()
    return out


def set_sleep(state: Dict[str, Any], asleep: bool) -> Dict[str, Any]:
    out = dict(state)
    out["asleep"] = bool(asleep)
    if asleep:
        out["last_sleep_at"] = _now()
    out["updated_at"] = _now()
    return out


def apply_patch(state: Dict[str, Any], patch: Dict[str, Any]) -> Dict[str, Any]:
    out = normalize(state, str(state.get("personality", "")))
    for key in ("energy", "sleep_debt", "tension", "pain"):
        if key in patch:
            try:
                out[key] = round(_clamp(float(patch[key])), 6)
            except (TypeError, ValueError):
                pass
    if "asleep" in patch:
        out = set_sleep(out, bool(patch["asleep"]))
    out["updated_at"] = _now()
    return out


ACTION_COSTS = {
    "soothe": (0.015, 0.01),
    "banter": (0.02, 0.01),
    "probe": (0.02, 0.02),
    "terse": (0.005, 0.005),
    "deliberate": (0.04, 0.03),
    "tool_report": (0.05, 0.02),
    "set_boundary": (0.025, 0.05),
    "handoff": (0.01, 0.02),
}


def affect_bias(state: Optional[Dict[str, Any]],
                cfg: Optional[Dict[str, Any]] = None,
                neutral: bool = False) -> Dict[str, float]:
    """Low energy/sleep and high tension/pain bias affect.

    ``neutral_guard`` keeps a neutral greeting from being taxed by a
    long-running exhaustion state on every turn; the body still shapes style
    through the summary, but does not keep pushing valence down.
    """
    if not state:
        return {"dv": 0.0, "da": 0.0}
    cfg = cfg or {}
    if neutral and cfg.get("neutral_guard", False):
        return {"dv": 0.0, "da": 0.0}
    energy = float(state.get("energy", 0.72))
    debt = float(state.get("sleep_debt", 0.18))
    tension = float(state.get("tension", 0.0))
    pain = float(state.get("pain", 0.0))
    gain = max(0.0, min(1.0, float(cfg.get("gain", 1.0))))
    dv = (-0.12 * max(0.0, 0.5 - energy) - 0.08 * max(0.0, debt - 0.5)
          - 0.06 * pain) * gain
    da = (0.12 * max(0.0, tension - 0.5) + 0.06 * pain) * gain
    cap = max(0.0, min(0.5, float(cfg.get("max_abs", 0.2))))
    return {"dv": round(max(-cap, min(cap, dv)), 6),
            "da": round(max(-cap, min(cap, da)), 6)}


def action_cost(behaviour: str) -> Dict[str, float]:
    energy, tension = ACTION_COSTS.get(behaviour, (0.02, 0.02))
    return {"energy": energy, "tension": tension}


def apply_regulation_cost(state: Dict[str, Any], cost: Dict[str, float]) -> Dict[str, Any]:
    """Apply emotion-regulation costs: tension and sleep debt."""
    out = normalize(state, str(state.get("personality", "")))
    try:
        out["tension"] = round(_clamp(float(out["tension"]) + float(cost.get("tension", 0.0))), 6)
        out["sleep_debt"] = round(_clamp(float(out["sleep_debt"]) + float(cost.get("fatigue", 0.0))), 6)
    except (TypeError, ValueError):
        return out
    out["updated_at"] = _now()
    return out


def apply_action_cost(state: Dict[str, Any], cost: Dict[str, float]) -> Dict[str, Any]:
    """Apply an action's energy/tension cost to the body state."""
    out = normalize(state, str(state.get("personality", "")))
    try:
        out["energy"] = round(_clamp(float(out["energy"]) - float(cost.get("energy", 0.0))), 6)
        out["tension"] = round(_clamp(float(out["tension"]) + float(cost.get("tension", 0.0))), 6)
    except (TypeError, ValueError):
        return out
    out["updated_at"] = _now()
    return out


def summary(state: Optional[Dict[str, Any]]) -> str:
    if not state:
        return ""
    energy = float(state.get("energy", 0.0))
    debt = float(state.get("sleep_debt", 0.0))
    tension = float(state.get("tension", 0.0))
    pain = float(state.get("pain", 0.0))
    lines = [
        f"精力 {energy:.2f} / 睡眠债 {debt:.2f} / 紧张 {tension:.2f}"
        + (f" / 疼痛 {pain:.2f}" if pain > 0.05 else ""),
    ]
    if state.get("asleep"):
        lines.append("状态：睡眠中")
    if energy < 0.35:
        lines.append("信号：精力偏低，优先短句，避免承诺长任务。")
    if debt > 0.65:
        lines.append("信号：睡眠债偏高，耐心和复杂任务能力下降。")
    if tension > 0.65:
        lines.append("信号：紧张偏高，先降低刺激，避免升级冲突。")
    return "\n".join(lines)


def digest(state: Optional[Dict[str, Any]]) -> str:
    raw = repr(sorted((state or {}).items())).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]
