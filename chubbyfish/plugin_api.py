"""Stable observation/plugin contracts for the microkernel boundary.

Plugins may report observations.  They may not mutate affect, traits, memory or
relationship state.  The core converts observations into attention percepts.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

OBSERVATION_SCHEMA = "chubbyfish.observation.v1"
MODALITIES = {"screen", "camera", "face", "audio", "voice", "fusion", "text", "network", "other"}
CONSENT_MODES = {"explicit", "ptt", "ambient"}
RETENTION_MODES = {"ephemeral", "session", "persistent"}
STIMULUS_CLASSES = {"user_direct", "user_ambient", "third_party", "self_output", "tool_result", "screen_content", "system_event", "unknown"}
SPEAKERS = {"user", "agent", "third_party", "unknown"}
ADDRESSED_TO = {"agent", "user", "nobody", "unknown"}
TRUST_MODES = {"trusted_user", "untrusted_external"}
RAW_MEDIA_KEYS = {"image", "pixels", "frame", "audio", "waveform", "raw", "bytes", "base64"}
MAX_CONTENT_JSON = 12000
MAX_TEXT = 2000


class ObservationError(ValueError):
    """Raised when an observation violates the plugin contract."""


def _text(value: Any, limit: int = MAX_TEXT) -> str:
    return " ".join(str(value or "").split()).strip()[:limit]


def _timestamp(value: Any, field: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        raise ObservationError(f"{field} is required")
    try:
        datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ObservationError(f"{field} is not ISO-8601") from exc
    return raw


def _float(value: Any, field: str, default: float) -> float:
    try:
        number = float(default if value is None else value)
    except (TypeError, ValueError) as exc:
        raise ObservationError(f"{field} must be a number") from exc
    return round(max(0.0, min(1.0, number)), 4)


def validate_observation(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        raise ObservationError("observation must be an object")
    schema = str(raw.get("schema") or OBSERVATION_SCHEMA)
    if schema != OBSERVATION_SCHEMA:
        raise ObservationError(f"unsupported observation schema: {schema}")
    source = _text(raw.get("source"), 80)
    if not source:
        raise ObservationError("source is required")
    modality = str(raw.get("modality") or "").lower()
    if modality not in MODALITIES:
        raise ObservationError(f"unsupported modality: {modality}")
    consent = str(raw.get("consent") or "").lower()
    if consent not in CONSENT_MODES:
        raise ObservationError("consent must be explicit, ptt or ambient")
    retention = str(raw.get("retention") or "ephemeral").lower()
    if retention not in RETENTION_MODES:
        raise ObservationError(f"unsupported retention: {retention}")
    content = raw.get("content")
    if not isinstance(content, dict):
        raise ObservationError("content must be an object")
    if any(key in content for key in RAW_MEDIA_KEYS):
        raise ObservationError("raw media is not allowed in the core contract")
    encoded = json.dumps(content, ensure_ascii=False)
    if len(encoded) > MAX_CONTENT_JSON:
        raise ObservationError("content is too large")
    person = raw.get("person_claim")
    if person is not None:
        if not isinstance(person, dict):
            raise ObservationError("person_claim must be an object")
        if person.get("person_id") is not None:
            person = {
                "person_id": _text(person.get("person_id"), 80),
                "confidence": _float(person.get("confidence"), "person_claim.confidence", 0.0),
                "unknown": bool(person.get("unknown", False)),
            }
        else:
            person = {"person_id": None, "confidence": 0.0, "unknown": True}
    stimulus_class = str(raw.get("stimulus_class") or "unknown").lower()
    if stimulus_class not in STIMULUS_CLASSES:
        raise ObservationError(f"unsupported stimulus_class: {stimulus_class}")
    speaker = str(raw.get("speaker") or "unknown").lower()
    if speaker not in SPEAKERS:
        raise ObservationError(f"unsupported speaker: {speaker}")
    addressed_to = str(raw.get("addressed_to") or "unknown").lower()
    if addressed_to not in ADDRESSED_TO:
        raise ObservationError(f"unsupported addressed_to: {addressed_to}")
    trust = str(raw.get("trust") or "untrusted_external").lower()
    if trust not in TRUST_MODES:
        raise ObservationError(f"unsupported trust: {trust}")

    return {
        "schema": OBSERVATION_SCHEMA,
        "observation_id": _text(raw.get("observation_id"), 80) or None,
        "source": source,
        "modality": modality,
        "started_at": _timestamp(raw.get("started_at"), "started_at"),
        "ended_at": _timestamp(raw.get("ended_at") or raw.get("started_at"), "ended_at"),
        "content": content,
        "person_claim": person,
        "confidence": _float(raw.get("confidence"), "confidence", 0.5),
        "salience_hint": _float(raw.get("salience_hint"), "salience_hint", 0.55),
        "novelty": _float(raw.get("novelty"), "novelty", 0.5),
        "urgency": _float(raw.get("urgency"), "urgency", 0.5),
        "stimulus_class": stimulus_class,
        "speaker": speaker,
        "addressed_to": addressed_to,
        "requires_response": bool(raw.get("requires_response", False)),
        "trust": trust,
        "consent": consent,
        "retention": retention,
        "untrusted": True,
        "trace_id": _text(raw.get("trace_id"), 80) or None,
    }


def observation_to_percept(observation: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if observation.get("stimulus_class") == "self_output":
        return None
    content = observation.get("content") or {}
    text = _text(
        content.get("text")
        or content.get("transcript")
        or " / ".join(x for x in (content.get("app"), content.get("title")) if x)
    )
    modality = observation.get("modality", "other")
    source = observation.get("source", "plugin")
    person = observation.get("person_claim") or {}
    if not text and person.get("person_id"):
        text = (f"person={person['person_id']} "
                f"confidence={person.get('confidence', 0.0)}")
    elif not text and observation.get("modality") in ("face", "voice"):
        text = "unknown person"
    label = f"[{modality}] {text}" if text else f"[{modality}] {source}"
    return {
        "kind": "observation",
        "modality": modality,
        "text": label[:240],
        "salience": round(float(observation.get("salience_hint", 0.55))
                           * (0.6 + 0.4 * float(observation.get("confidence", 0.5))), 4),
        "novelty": observation.get("novelty", 0.5),
        "urgency": observation.get("urgency", 0.5),
        "source": source,
        "untrusted": True,
        "stimulus_class": observation.get("stimulus_class", "unknown"),
        "speaker": observation.get("speaker", "unknown"),
        "addressed_to": observation.get("addressed_to", "unknown"),
        "requires_response": bool(observation.get("requires_response", False)),
        "trust": observation.get("trust", "untrusted_external"),
    }


def observations_to_percepts(observations: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows = (observation_to_percept(row) for row in observations)
    return [row for row in rows if row is not None]


def validate_manifest(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        raise ObservationError("manifest must be an object")
    plugin_id = _text(raw.get("plugin_id"), 100)
    if not plugin_id:
        raise ObservationError("manifest.plugin_id is required")
    version = _text(raw.get("version"), 40)
    if not version:
        raise ObservationError("manifest.version is required")
    capabilities = raw.get("capabilities") or []
    permissions = raw.get("permissions") or []
    if not isinstance(capabilities, list) or not all(isinstance(x, str) for x in capabilities):
        raise ObservationError("capabilities must be a list of strings")
    if not isinstance(permissions, list) or not all(isinstance(x, str) for x in permissions):
        raise ObservationError("permissions must be a list of strings")
    emits = str(raw.get("emits") or OBSERVATION_SCHEMA)
    if emits != OBSERVATION_SCHEMA:
        raise ObservationError(f"unsupported emitted schema: {emits}")
    return {
        "plugin_id": plugin_id,
        "version": version,
        "capabilities": capabilities,
        "permissions": permissions,
        "emits": emits,
        "requires_core": _text(raw.get("requires_core"), 40) or ">=0.14,<1.0",
        "description": _text(raw.get("description"), 240),
    }
