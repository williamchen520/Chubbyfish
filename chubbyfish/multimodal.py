"""Multimodal percepts from video, audio and explicit self-report.

There is no thermal, tactile or humidity hardware in this layer.  Visual
warmth is a property of the scene, not a body/room temperature; the only
temperature value is ``self_report.temperature_c``.
"""

from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

# channel -> (min, max, unit)
SPECS: Dict[str, Dict[str, Tuple[float, float, str]]] = {
    "visual": {
        "light_cct_k": (1000.0, 12000.0, "kelvin"),
        "illuminance_lux": (0.0, 100000.0, "lux"),
        "motion": (0.0, 1.0, "ratio"),
        "face_present": (0.0, 1.0, "ratio"),
        "gaze_on_screen": (0.0, 1.0, "ratio"),
        "blink_rate": (0.0, 60.0, "per_min"),
        "smile_hint": (0.0, 1.0, "ratio"),
        "eye_blink": (0.0, 1.0, "ratio"),
    },
    "audio": {
        "speech_rate": (0.0, 10.0, "syllables_per_s"),
        "energy": (0.0, 1.0, "ratio"),
        "pause_ratio": (0.0, 1.0, "ratio"),
        "noise_db": (0.0, 120.0, "db"),
        "laughter": (0.0, 1.0, "ratio"),
        "sigh": (0.0, 1.0, "ratio"),
        "arousal_hint": (0.0, 1.0, "ratio"),
        "tension_hint": (0.0, 1.0, "ratio"),
    },
    "self_report": {
        "temperature_c": (-20.0, 50.0, "celsius"),
        "comfort": (0.0, 1.0, "ratio"),
        "touch_comfort": (0.0, 1.0, "ratio"),
        "pain": (0.0, 1.0, "ratio"),
        "cold": (0.0, 1.0, "ratio"),
        "hot": (0.0, 1.0, "ratio"),
    },
}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize(raw: Dict[str, Any], *, now: Optional[str] = None) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("observation must be an object")
    modality = str(raw.get("modality") or "")
    channel = str(raw.get("channel") or "")
    if modality not in SPECS or channel not in SPECS[modality]:
        raise ValueError(f"unknown modality/channel: {modality}/{channel}")
    low, high, unit = SPECS[modality][channel]
    try:
        value = float(raw.get("value"))
    except (TypeError, ValueError) as exc:
        raise ValueError("observation value must be numeric") from exc
    return {
        "id": str(raw.get("id") or uuid.uuid4().hex),
        "modality": modality,
        "channel": channel,
        "value": round(_clamp(value, low, high), 4),
        "unit": unit,
        "confidence": round(_clamp(raw.get("confidence", 0.8), 0.0, 1.0), 4),
        "source": str(raw.get("source") or modality)[:80],
        "observed_at": str(raw.get("observed_at") or now or _now()),
        "ttl_seconds": max(1, int(raw.get("ttl_seconds", 120))),
    }


def _latest(percepts: Iterable[Dict[str, Any]]) -> Dict[Tuple[str, str], Dict[str, Any]]:
    out: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for percept in percepts:
        key = (percept["modality"], percept["channel"])
        previous = out.get(key)
        if previous is None or float(percept["confidence"]) >= float(previous["confidence"]):
            out[key] = percept
    return out


def fuse(raw: Iterable[Dict[str, Any]], *, now: Optional[str] = None) -> Dict[str, Any]:
    percepts = [normalize(row, now=now) for row in raw or []]
    if not percepts:
        return {
            "percepts": [],
            "appraisal": {},
            "self_report": {},
            "sources": [],
            "summary": "",
            "not_a_diagnosis": True,
        }
    latest = _latest(percepts)

    def get(modality: str, channel: str) -> Optional[float]:
        row = latest.get((modality, channel))
        return float(row["value"]) if row else None

    def norm(value: Optional[float], scale: float) -> float:
        return 0.0 if value is None else _clamp(value / scale, 0.0, 1.0)

    cct = get("visual", "light_cct_k")
    lux = get("visual", "illuminance_lux")
    motion = get("visual", "motion") or 0.0
    gaze = get("visual", "gaze_on_screen") or 0.0
    blink = get("visual", "blink_rate")
    energy = get("audio", "energy") or 0.0
    speech = get("audio", "speech_rate")
    pause = get("audio", "pause_ratio") or 0.0
    noise_db = get("audio", "noise_db")
    laughter = get("audio", "laughter") or 0.0
    sigh = get("audio", "sigh") or 0.0
    arousal_hint = get("audio", "arousal_hint")
    tension_hint = get("audio", "tension_hint")
    smile_hint = get("visual", "smile_hint")
    eye_blink = get("visual", "eye_blink")

    visual_warmth = None
    if cct is not None:
        visual_warmth = round(_clamp((6500.0 - cct) / 3800.0, 0.0, 1.0), 4)
    light_level = None if lux is None else round(_clamp(math.log10(max(1.0, lux)) / 5.0, 0.0, 1.0), 4)
    light_fit = 0.55 if light_level is None else round(1.0 - abs(light_level - 0.55) * 1.2, 4)
    noise_level = None if noise_db is None else round(_clamp((noise_db - 30.0) / 50.0, 0.0, 1.0), 4)
    speech_norm = norm(speech, 6.0)
    blink_norm = norm(blink, 30.0)
    vocal_arousal = round(_clamp(
        0.45 * energy + 0.35 * speech_norm + 0.2 * (arousal_hint or 0.0),
        0.0, 1.0,
    ), 4)
    engagement = round(_clamp(
        0.4 * gaze + 0.2 * (1.0 if get("visual", "face_present") else 0.0)
        + 0.2 * energy + 0.2 * (1.0 - pause) - 0.2 * (noise_level or 0.0),
        0.0, 1.0,
    ), 4)
    fatigue = round(_clamp(
        0.4 * blink_norm + 0.3 * pause + 0.3 * (1.0 - energy)
        + 0.1 * sigh + 0.1 * (eye_blink or 0.0),
        0.0, 1.0,
    ), 4)
    overload = round(_clamp(
        0.4 * (noise_level or 0.0) + 0.3 * speech_norm
        + 0.2 * motion + 0.1 * (1.0 - pause) + 0.1 * (tension_hint or 0.0),
        0.0, 1.0,
    ), 4)

    derived_comfort = round(_clamp(
        0.35 * (visual_warmth if visual_warmth is not None else 0.5)
        + 0.25 * (1.0 - (noise_level if noise_level is not None else 0.2))
        + 0.2 * light_fit + 0.2 * (1.0 - overload),
        0.0, 1.0,
    ), 4)

    self_comfort = get("self_report", "comfort")
    self_temp = get("self_report", "temperature_c")
    self_touch = get("self_report", "touch_comfort")
    pain = get("self_report", "pain")
    cold = get("self_report", "cold")
    hot = get("self_report", "hot")

    comfort = derived_comfort
    if self_comfort is not None:
        comfort = 0.7 * self_comfort + 0.3 * derived_comfort
    if self_temp is not None:
        temp_fit = 1.0 - min(1.0, abs(22.0 - self_temp) / 12.0)
        comfort = 0.5 * comfort + 0.3 * temp_fit + 0.2 * derived_comfort
    if cold is not None:
        comfort -= 0.2 * cold
    if hot is not None:
        comfort -= 0.15 * hot
    if self_touch is not None:
        comfort = 0.7 * comfort + 0.3 * self_touch
    if pain is not None:
        comfort -= 0.35 * pain
    comfort = round(_clamp(comfort, 0.0, 1.0), 4)

    has_audio = any(percept["modality"] == "audio" for percept in percepts)
    has_visual = any(percept["modality"] == "visual" for percept in percepts)
    has_self = any(percept["modality"] == "self_report" for percept in percepts)
    appraisal = {}
    if visual_warmth is not None:
        appraisal["visual_warmth"] = visual_warmth
    if light_level is not None:
        appraisal["light_level"] = light_level
    if noise_level is not None:
        appraisal["noise_level"] = noise_level
    if has_audio and (energy or speech is not None):
        appraisal["vocal_arousal"] = vocal_arousal
    if has_visual or has_audio:
        appraisal["engagement"] = engagement
        appraisal["fatigue"] = fatigue
        appraisal["overload"] = overload
    if has_visual or has_audio or has_self:
        appraisal["comfort"] = comfort
    if has_audio and laughter:
        appraisal["laughter"] = round(laughter, 4)
    if smile_hint is not None:
        appraisal["smile_hint"] = round(smile_hint, 4)
    self_view = {
        "temperature_c": self_temp,
        "comfort": self_comfort,
        "touch_comfort": self_touch,
        "pain": pain,
        "cold": cold,
        "hot": hot,
    }
    self_view = {key: value for key, value in self_view.items() if value is not None}
    sources = sorted({percept["modality"] for percept in percepts})

    parts = []
    if visual_warmth is not None:
        parts.append(f"视觉暖感 {visual_warmth:.2f}")
    if light_level is not None:
        parts.append(f"光感 {light_level:.2f}")
    if noise_level is not None:
        parts.append(f"噪声 {noise_level:.2f}")
    if "engagement" in appraisal:
        parts.append(f"投入 {engagement:.2f}")
    if "fatigue" in appraisal:
        parts.append(f"疲劳 {fatigue:.2f}")
    if "overload" in appraisal:
        parts.append(f"过载 {overload:.2f}")
    if "comfort" in appraisal:
        parts.append(f"舒适 {comfort:.2f}")
    if self_temp is not None:
        parts.append(f"自述温度 {self_temp:.1f}℃")
    summary = "【感知摘要】" + "；".join(parts) if parts else ""

    return {
        "percepts": percepts,
        "appraisal": appraisal,
        "self_report": self_view,
        "sources": sources,
        "summary": summary,
        "not_a_diagnosis": True,
    }
