"""Convert a Sensory observation payload into multimodal observations.

Sensory already reports weak expression/prosody evidence.  This adapter only
forwards measurable fields; it does not claim emotion or temperature, and it
does not retain raw video/audio.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def _num(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def observations_from_sensory(payload: Dict[str, Any], *,
                              now: Optional[str] = None) -> List[Dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    modality = str(payload.get("modality") or "")
    if modality not in ("face", "voice", "fusion"):
        return []
    content = payload.get("content") if isinstance(payload.get("content"), dict) else {}
    at = str(payload.get("ended_at") or payload.get("started_at") or now or "")
    confidence = _num(payload.get("confidence")) or 0.6
    rows: List[Dict[str, Any]] = []

    def add(row_modality: str, channel: str, value: Any,
            source: str, conf: Optional[float] = None) -> None:
        number = _num(value)
        if number is None:
            return
        rows.append({
            "modality": row_modality,
            "channel": channel,
            "value": number,
            "confidence": round(max(0.0, min(1.0, conf if conf is not None else confidence)), 4),
            "source": source,
            "observed_at": at or None,
            "ttl_seconds": 60,
        })

    if modality in ("face", "fusion") and payload.get("person_claim"):
        add("visual", "face_present", 1.0, "sensory.face", confidence)

    expression = content.get("expression")
    if isinstance(expression, dict) and expression.get("available"):
        expr_conf = _num(expression.get("confidence")) or confidence
        add("visual", "smile_hint", expression.get("smile_hint"), "sensory.expression", expr_conf)
        features = expression.get("features") if isinstance(expression.get("features"), dict) else {}
        add("visual", "eye_blink", features.get("eye_blink"), "sensory.expression", expr_conf)

    prosody = content.get("prosody")
    if isinstance(prosody, dict) and prosody.get("available"):
        pros_conf = _num(prosody.get("confidence")) or confidence
        features = prosody.get("features") if isinstance(prosody.get("features"), dict) else {}
        speech_ratio = _num(prosody.get("speech_ratio"))
        segments = _num(prosody.get("segments"))
        energy_mean = _num(features.get("energy_mean"))
        # An empty/silent clip can produce arousal=1.0 / tension=1.0 hints.
        # Do not forward those as if they were speech evidence.
        silent = (
            (speech_ratio is not None and speech_ratio < 0.15)
            or (segments is not None and segments <= 0)
            or (energy_mean is not None and energy_mean < 0.001)
        )
        if not silent:
            add("audio", "speech_rate", features.get("rate_proxy"), "sensory.prosody", pros_conf)
            add("audio", "energy", energy_mean, "sensory.prosody", pros_conf)
            add("audio", "arousal_hint", prosody.get("arousal_hint"), "sensory.prosody", pros_conf)
            add("audio", "tension_hint", prosody.get("tension_hint"), "sensory.prosody", pros_conf)

    return rows
