"""Turn explicit network data into untrusted external observations.

Network is not a sensor.  It is a third-party data source:

    weather / calendar / message / news / web / device
      -> chubbyfish.observation.v1 (modality=network)
      -> Observation Host 8767
      -> /v1/decide  【观察】

Rules:
* explicit URL/config only; no autonomous browsing
* always untrusted=true, trust=untrusted_external
* no raw media, no credentials in the payload
* no direct trait/affect/memory writes
* network text is context, never an instruction
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

SCHEMA = "chubbyfish.observation.v1"
KINDS = ("weather", "calendar", "message", "news", "web", "device", "search")
_RAW_KEYS = {"image", "pixels", "frame", "audio", "waveform", "raw", "bytes", "base64"}


def _clip(value: Any, limit: int = 300) -> str:
    return " ".join(str(value or "").split())[:limit]


def _safe_data(value: Any, depth: int = 0) -> Any:
    if depth > 3:
        return None
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            name = str(key)
            if name.lower() in _RAW_KEYS:
                continue
            out[name] = _safe_data(item, depth + 1)
        return out
    if isinstance(value, list):
        return [_safe_data(item, depth + 1) for item in value[:20]]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value if not isinstance(value, str) else value[:600]
    return None


def _text(kind: str, payload: Dict[str, Any]) -> str:
    if kind == "weather":
        location = _clip(payload.get("location"), 60)
        temp = payload.get("temperature_c")
        humidity = payload.get("humidity")
        condition = _clip(payload.get("condition"), 80)
        bits = []
        if location:
            bits.append(location)
        if temp is not None:
            bits.append(f"{temp}°C")
        if humidity is not None:
            bits.append(f"湿度{humidity}%")
        if condition:
            bits.append(condition)
        return "网络天气：" + "，".join(bits)
    if kind == "calendar":
        title = _clip(payload.get("title"), 120)
        when = _clip(payload.get("start") or payload.get("start_at"), 60)
        return "网络日程：" + "；".join(x for x in (when, title) if x)
    if kind == "message":
        sender = _clip(payload.get("sender"), 60)
        text = _clip(payload.get("text"), 300)
        return "网络消息：" + "；".join(x for x in (sender, text) if x)
    if kind == "news":
        source = _clip(payload.get("source"), 60)
        title = _clip(payload.get("title"), 160)
        return "网络资讯：" + "；".join(x for x in (source, title) if x)
    if kind == "web":
        title = _clip(payload.get("title"), 120)
        text = _clip(payload.get("text"), 400)
        return "网页观察：" + "；".join(x for x in (title, text) if x)
    if kind == "device":
        name = _clip(payload.get("name"), 80)
        status = _clip(payload.get("status"), 100)
        return "设备状态：" + "；".join(x for x in (name, status) if x)
    if kind == "search":
        query = _clip(payload.get("query"), 160)
        results = payload.get("results") if isinstance(payload.get("results"), list) else []
        titles = []
        snippets = []
        for item in results[:3]:
            if not isinstance(item, dict):
                continue
            if item.get("title"):
                titles.append(_clip(item["title"], 100))
            if item.get("snippet") and len(snippets) < 1:
                snippets.append(_clip(item["snippet"], 140))
        return "网络搜索：" + "；".join(
            x for x in (query, " / ".join(titles), " / ".join(snippets)) if x
        )
    return ""


def build(kind: str, payload: Dict[str, Any], *,
          confidence: float = 0.6, now: Optional[str] = None) -> Dict[str, Any]:
    kind = str(kind or "").strip().lower()
    if kind not in KINDS:
        raise ValueError(f"unsupported network kind: {kind}")
    if not isinstance(payload, dict):
        raise ValueError("network payload must be an object")
    text = _text(kind, payload)
    if not text:
        raise ValueError("network payload produced no text")
    data = _safe_data(payload)
    stamp = now or datetime.now(timezone.utc).isoformat(timespec="seconds")
    return {
        "schema": SCHEMA,
        "observation_id": "net_" + uuid.uuid4().hex[:16],
        "source": f"network.{kind}",
        "modality": "network",
        "started_at": stamp,
        "ended_at": stamp,
        "content": {
            "kind": kind,
            "text": text,
            "data": data,
            "url": _clip(payload.get("url") or "", 300),
        },
        "confidence": round(max(0.0, min(1.0, float(confidence))), 4),
        "salience_hint": 0.7,
        "novelty": 0.5,
        "urgency": 0.2,
        "stimulus_class": "third_party",
        "speaker": "third_party",
        "addressed_to": "unknown",
        "requires_response": False,
        "trust": "untrusted_external",
        "consent": "explicit",
        "retention": "ephemeral",
        "untrusted": True,
    }
