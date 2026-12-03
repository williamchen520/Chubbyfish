"""Stable person identity, separate from episodic memory.

A name is a label on a person, not an event. This module keeps the identity
anchor stable while exposing a retrieval confidence so the prompt can say
"known", "uncertain", or "tip-of-the-tongue" instead of inventing a name.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

NAME_KNOWN = 0.80
NAME_UNCERTAIN = 0.40
NAME_TIP = 0.15


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def empty(person_id: str, display_name: str = "") -> Dict[str, Any]:
    return {
        "version": 1,
        "person_id": str(person_id),
        "canonical_name": str(display_name or ""),
        "aliases": [],
        "relationship": "",
        "identifiers": {"face": [], "voice": []},
        "source": "",
        "confidence": 0.0,
        "name_confidence": 0.0,
        "last_confirmed_at": None,
        "consent": "explicit",
        "updated_at": _now(),
    }


def normalize(raw: Optional[Dict[str, Any]], person_id: str) -> Dict[str, Any]:
    base = empty(person_id)
    if not isinstance(raw, dict):
        return base
    base["person_id"] = str(raw.get("person_id") or person_id)
    base["canonical_name"] = str(raw.get("canonical_name") or "")[:120]
    aliases = raw.get("aliases")
    if isinstance(aliases, list):
        base["aliases"] = [str(item)[:120] for item in aliases if str(item).strip()][:12]
    base["relationship"] = str(raw.get("relationship") or "")[:120]
    identifiers = raw.get("identifiers")
    if isinstance(identifiers, dict):
        for key in ("face", "voice"):
            values = identifiers.get(key)
            if isinstance(values, list):
                base["identifiers"][key] = [str(item)[:160] for item in values if str(item).strip()][:12]
    base["source"] = str(raw.get("source") or "")[:40]
    for key, default in (("confidence", 0.0), ("name_confidence", 0.0)):
        try:
            base[key] = round(max(0.0, min(1.0, float(raw.get(key, default)))), 4)
        except (TypeError, ValueError):
            base[key] = default
    base["last_confirmed_at"] = raw.get("last_confirmed_at")
    base["consent"] = str(raw.get("consent") or "explicit")[:32]
    base["updated_at"] = str(raw.get("updated_at") or base["updated_at"])
    return base


def apply_patch(model: Dict[str, Any], patch: Dict[str, Any],
                source: str = "stated", confidence: float = 0.9) -> Dict[str, Any]:
    out = normalize(model, str(model.get("person_id") or ""))
    name = patch.get("canonical_name") or patch.get("name")
    if name:
        name = str(name).strip()[:120]
        if name:
            out["canonical_name"] = name
            out["source"] = str(source)[:40]
            out["confidence"] = round(max(0.0, min(1.0, float(confidence))), 4)
            out["name_confidence"] = out["confidence"]
            out["last_confirmed_at"] = _now()
    aliases = patch.get("aliases")
    if isinstance(aliases, list):
        for alias in aliases:
            value = str(alias).strip()[:120]
            if value and value not in out["aliases"]:
                out["aliases"].append(value)
    relationship = patch.get("relationship")
    if relationship is not None:
        out["relationship"] = str(relationship).strip()[:120]
    identifiers = patch.get("identifiers")
    if isinstance(identifiers, dict):
        for key in ("face", "voice"):
            values = identifiers.get(key)
            if not isinstance(values, list):
                continue
            for value in values:
                value = str(value).strip()[:160]
                if value and value not in out["identifiers"][key]:
                    out["identifiers"][key].append(value)
    out["updated_at"] = _now()
    return out




def matches_identifier(model: Optional[Dict[str, Any]], *,
                       face: Optional[str] = None,
                       voice: Optional[str] = None) -> bool:
    if not isinstance(model, dict):
        return False
    identifiers = model.get("identifiers") or {}
    face = str(face or "").strip()
    voice = str(voice or "").strip()
    if face and face in (identifiers.get("face") or []):
        return True
    if voice and voice in (identifiers.get("voice") or []):
        return True
    return False


def resolve(people: Iterable[Dict[str, Any]], *,
            face: Optional[str] = None,
            voice: Optional[str] = None) -> Optional[Dict[str, Any]]:
    for model in people:
        if matches_identifier(model, face=face, voice=voice):
            return model
    return None


def name_status(model: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(model, dict):
        return {"status": "unknown", "name": "", "confidence": 0.0}
    name = str(model.get("canonical_name") or "").strip()
    try:
        confidence = float(model.get("name_confidence", model.get("confidence", 0.0)))
    except (TypeError, ValueError):
        confidence = 0.0
    if not name or confidence < NAME_TIP:
        status = "unknown"
    elif confidence < NAME_UNCERTAIN:
        status = "tip"
    elif confidence < NAME_KNOWN:
        status = "uncertain"
    else:
        status = "known"
    return {"status": status, "name": name, "confidence": round(confidence, 4)}


def summary(model: Optional[Dict[str, Any]]) -> str:
    if not isinstance(model, dict):
        return ""
    state = name_status(model)
    name = state["name"]
    if not name:
        return "我记得这个人，但还不知道名字。"
    if state["status"] == "known":
        lines = [f"名字：{name}"]
    elif state["status"] == "uncertain":
        lines = [f"名字：可能是 {name}，但不够确定；先不要假装完全确定。"]
    elif state["status"] == "tip":
        lines = [f"我记得这个人，但名字一时想不起来（可能是 {name}）。"]
    else:
        lines = ["我记得这个人，但名字想不起来；不要猜。"]
    if model.get("relationship"):
        lines.append(f"关系：{model['relationship']}")
    if model.get("aliases"):
        lines.append("别名：" + "、".join(model["aliases"][:6]))
    return "\n".join(lines)


def summary_for_prompt(model: Optional[Dict[str, Any]]) -> str:
    """Identity line with an explicit instruction for uncertain names."""
    state = name_status(model)
    if not state["name"]:
        return ""
    if state["status"] == "known":
        return f"【用户身份·最高优先级】用户叫 {state['name']}；如果旧记忆、观察或上下文与这里冲突，以这里为准。"
    if state["status"] == "uncertain":
        return (
            f"【用户身份·不够确定】用户可能是 {state['name']}，"
            "不要把这当成百分之百确定；如果叫错，先道歉并请对方确认。"
        )
    return (
        "【用户身份·名字检索失败】你认得这个人，但名字想不起来；"
        "不要猜名字，直接承认“我一时想不起来”，可以请对方给一个字或提示。"
    )
