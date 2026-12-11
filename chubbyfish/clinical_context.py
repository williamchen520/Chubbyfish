"""Build a small, fresh, query-relevant clinical hypothesis section.

The section is deliberately not a transcript and not a diagnosis.  Old or
irrelevant structures are dropped instead of being injected forever.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


DEFAULT_CONFIG = {
    "enabled": True,
    "max_chars": 700,
    "formulation_max_age_days": 90,
    "schema_max_age_days": 30,
    "session_max_age_hours": 168,
    "alliance_max_age_days": 30,
    "min_schema_confidence": 0.4,
    "schema_relevance_min": 0.12,
}


def _clip(value: Any, limit: int = 80) -> str:
    return " ".join(str(value or "").split())[:limit]


def _parse_time(value: Any) -> Optional[datetime]:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _age_hours(row: Dict[str, Any], now: datetime) -> Optional[float]:
    stamp = _parse_time(row.get("created_at") or row.get("updated_at"))
    if stamp is None:
        return None
    return (now - stamp).total_seconds() / 3600.0


def _fresh(row: Optional[Dict[str, Any]], now: datetime, max_hours: float) -> bool:
    if not row:
        return False
    age = _age_hours(row, now)
    return age is None or age <= float(max_hours)


def _units(text: str) -> set[str]:
    value = "".join(char.lower() for char in str(text or "") if char.isalnum() or "\u4e00" <= char <= "\u9fff")
    if len(value) < 2:
        return {value} if value else set()
    return {value[index:index + 2] for index in range(len(value) - 1)}


def _relevance(query: str, *parts: Any) -> float:
    q = _units(query)
    if not q:
        return 0.0
    target = _units("".join(str(part or "") for part in parts))
    return len(q & target) / len(q)


def _best_schema(schemas: Sequence[Dict[str, Any]], query: str,
                 min_confidence: float, min_relevance: float) -> Optional[Dict[str, Any]]:
    active = [
        item for item in schemas
        if isinstance(item, dict) and item.get("active", True)
        and float(item.get("confidence", 0.5)) >= float(min_confidence)
    ]
    if not active:
        return None
    if not query.strip():
        return active[0]
    scored = [
        (_relevance(query, item.get("trigger"), item.get("belief"), item.get("coping")), item)
        for item in active
    ]
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored[0][1] if scored and scored[0][0] >= float(min_relevance) else None


def build(formulation: Optional[Dict[str, Any]], schema: Optional[Dict[str, Any]],
          session: Optional[Dict[str, Any]], alliance: Optional[Dict[str, Any]],
          query: str = "", cfg: Optional[Dict[str, Any]] = None,
          now: Optional[datetime] = None) -> Dict[str, Any]:
    conf = dict(DEFAULT_CONFIG)
    conf.update(cfg or {})
    if not conf.get("enabled", True):
        return {"text": "", "injected": False, "sources": []}
    now = now or datetime.now(timezone.utc)
    lines: List[str] = []
    sources: List[str] = []

    if _fresh(formulation, now, float(conf["formulation_max_age_days"]) * 24):
        bits: List[str] = []
        if formulation.get("presenting"):
            bits.append("主诉：" + _clip(formulation["presenting"]))
        beliefs = formulation.get("core_beliefs") or []
        if beliefs:
            bits.append("核心信念：" + _clip(beliefs[0], 60))
        if formulation.get("protective"):
            bits.append("保护：" + _clip(formulation["protective"], 60))
        cycles = formulation.get("maintaining_cycles") or []
        if cycles:
            bits.append("循环：" + _clip(cycles[0], 70))
        if bits:
            lines.append("- 个案：" + "；".join(bits))
            sources.append("formulation")

    if _fresh(schema, now, float(conf["schema_max_age_days"]) * 24):
        selected = _best_schema(
            schema.get("schemas") or [], query,
            float(conf["min_schema_confidence"]), float(conf["schema_relevance_min"]),
        )
        if selected:
            text = (
                "触发：" + _clip(selected.get("trigger"), 40)
                + "→信念：" + _clip(selected.get("belief"), 50)
                + "→应对：" + _clip(selected.get("coping"), 40)
            )
            lines.append(f"- 图式：{text}（{float(selected.get('confidence', 0.5)):.2f}）")
            sources.append("schema")

    if _fresh(session, now, float(conf["session_max_age_hours"])):
        bits = []
        agenda = session.get("agenda") or []
        if agenda and session.get("status") != "closed":
            bits.append("议程：" + _clip("；".join(str(x) for x in agenda[:2]), 80))
        capsule = session.get("capsule")
        if capsule:
            bits.append("摘要：" + _clip(capsule, 80))
        next_steps = session.get("next_steps") or []
        if next_steps:
            bits.append("下一步：" + _clip("；".join(str(x) for x in next_steps[:1]), 50))
        if bits:
            lines.append("- 本次：" + "；".join(bits))
            sources.append("session")

    if _fresh(alliance, now, float(conf["alliance_max_age_days"]) * 24):
        unrepaired = sum(1 for item in alliance.get("ruptures") or [] if not item.get("repaired"))
        lines.append(
            f"- 联盟：bond {float(alliance.get('bond', 0.5)):.2f}；未修复破裂 {unrepaired}"
        )
        sources.append("alliance")

    if not lines:
        return {"text": "", "injected": False, "sources": []}
    text = "【临床摘要】（假设，不是诊断）\n" + "\n".join(lines)
    limit = max(120, int(conf["max_chars"]))
    if len(text) > limit:
        text = text[:limit].rsplit("\n", 1)[0].rstrip() + "\n…"
    return {"text": text, "injected": True, "sources": sources}
