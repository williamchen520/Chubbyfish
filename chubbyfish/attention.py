"""A small attention bottleneck and working-memory focus (M6).

This is a functional capacity limit, not a claim of consciousness.  Many
signals compete for a few slots; only the winners enter the current focus and
the inner-thought line.  The buffer is carried in session state, so focus can
persist across turns and decay when it is not refreshed.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

from . import perception as perception_module


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


SYNTHETIC_MARKERS = ("【你脑子里的记忆】", "【刚才和主人聊过】")


def is_synthetic_prompt(text: Any) -> bool:
    value = " ".join(str(text or "").split()).strip()
    if not value:
        return True
    return value.startswith("【") or any(marker in value for marker in SYNTHETIC_MARKERS)


def _candidate(kind: str, text: str, salience: float, source: str = "") -> Optional[Dict[str, Any]]:
    text = " ".join(str(text or "").split()).strip()
    if not text or is_synthetic_prompt(text):
        return None
    return {
        "kind": kind,
        "text": text[:240],
        "salience": round(_clamp(salience), 4),
        "source": source or kind,
    }


def candidates(
    *,
    recalled: Iterable[Dict[str, Any]] = (),
    intentions: Iterable[Dict[str, Any]] = (),
    due_intentions: Iterable[Dict[str, Any]] = (),
    self_model: Optional[Dict[str, Any]] = None,
    user_model: Optional[Dict[str, Any]] = None,
    body_state: Optional[Dict[str, Any]] = None,
    affect: Optional[Dict[str, Any]] = None,
    percepts: Optional[Iterable[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for row in due_intentions or []:
        item = _candidate("intention", row.get("text", ""), 0.96, "due_intention")
        if item:
            out.append(item)
    for row in intentions or []:
        if row.get("status", "open") != "open":
            continue
        item = _candidate("intention", row.get("text", ""), 0.55, "intention")
        if item:
            out.append(item)
    for row in recalled or []:
        activation = float(row.get("activation", 0.0))
        importance = float(row.get("importance", 5.0)) / 10.0
        item = _candidate(
            "memory", row.get("text", ""),
            max(0.15, min(0.9, 0.35 + 0.25 * max(0.0, activation) + 0.25 * importance)),
            "memory",
        )
        if item:
            out.append(item)
    if self_model:
        for section, weight in (("boundaries", 0.78), ("values", 0.62), ("commitments", 0.58)):
            for row in self_model.get(section) or []:
                text = row.get("text") if isinstance(row, dict) else row
                item = _candidate("self", text or "", weight, section)
                if item:
                    out.append(item)
    if user_model:
        for section, weight in (("boundaries", 0.7), ("preferences", 0.5), ("facts", 0.45), ("beliefs", 0.4)):
            for row in user_model.get(section) or []:
                text = row.get("text") if isinstance(row, dict) else row
                item = _candidate("user", text or "", weight, section)
                if item:
                    out.append(item)
    if body_state:
        energy = float(body_state.get("energy", 1.0))
        debt = float(body_state.get("sleep_debt", 0.0))
        tension = float(body_state.get("tension", 0.0))
        if energy < 0.35:
            out.append(_candidate("body", "精力偏低，先省点力气", 0.8, "energy"))
        if debt > 0.65:
            out.append(_candidate("body", "睡眠债偏高，别接长任务", 0.82, "sleep_debt"))
        if tension > 0.65:
            out.append(_candidate("body", "紧张偏高，先降低刺激", 0.78, "tension"))
    for item in perception_module.candidates(list(percepts or [])):
        out.append(item)
    if affect:
        valence = float(affect.get("valence", 0.0))
        arousal = float(affect.get("arousal", 0.0))
        if abs(valence) > 0.45:
            label = "情绪很强" if valence < 0 else "心情很好"
            out.append(_candidate("affect", label, 0.58 + 0.2 * abs(valence), "affect"))
        if arousal > 0.75:
            out.append(_candidate("affect", "唤醒度偏高，先稳住", 0.62, "arousal"))
    return [row for row in out if row]


def select(
    prior: Iterable[Dict[str, Any]] = (),
    incoming: Iterable[Dict[str, Any]] = (),
    capacity: int = 5,
    prior_decay: float = 0.55,
) -> List[Dict[str, Any]]:
    """Decay prior focus, merge duplicates, keep the top ``capacity`` items."""
    merged: Dict[str, Dict[str, Any]] = {}
    for row in prior or []:
        if not isinstance(row, dict) or not row.get("text"):
            continue
        if is_synthetic_prompt(row.get("text")):
            continue
        item = dict(row)
        item["salience"] = round(_clamp(float(item.get("salience", 0.0)) * prior_decay), 4)
        key = f"{item.get('kind')}:{item.get('text')}"
        if item["salience"] > 0.01:
            merged[key] = item
    for row in incoming or []:
        if not isinstance(row, dict) or not row.get("text"):
            continue
        if is_synthetic_prompt(row.get("text")):
            continue
        key = f"{row.get('kind')}:{row.get('text')}"
        old = merged.get(key)
        if old is None or float(row.get("salience", 0.0)) >= float(old.get("salience", 0.0)):
            merged[key] = dict(row)
    ranked = sorted(merged.values(), key=lambda x: float(x.get("salience", 0.0)), reverse=True)
    return ranked[: max(1, int(capacity))]


def inner_thought(focus: Iterable[Dict[str, Any]], affect: Optional[Dict[str, Any]] = None,
                  body_state: Optional[Dict[str, Any]] = None) -> str:
    rows = list(focus or [])
    body = body_state or {}
    if rows:
        top = rows[0]
        kind = top.get("kind")
        text = str(top.get("text", "")).strip()
        if kind == "intention":
            return f"先记住：{text}。"
        if kind == "body":
            return f"{text}。"
        if kind == "memory":
            return f"我想起：{text}。"
        if kind == "user":
            return f"关于对方：{text}。"
        if kind == "screen":
            return f"我瞥了一眼屏幕：{text}。"
        if kind == "observation":
            return f"我注意到：{text}。"
        if kind == "self":
            return f"我不能忘记：{text}。"
    affect = affect or {}
    if float(body.get("tension", 0.0)) > 0.65:
        return "先别把话说重。"
    if float(affect.get("valence", 0.0)) < -0.4:
        return "先听清楚，再回应。"
    return "先听清楚眼前这句话。"


def summary(focus: Iterable[Dict[str, Any]], inner: str = "", limit: int = 5) -> str:
    rows = list(focus or [])
    lines = []
    for index, row in enumerate(rows[:limit], 1):
        lines.append(f"{index}. [{row.get('kind')}] {row.get('text')}（{float(row.get('salience', 0)):.2f}）")
    if inner:
        lines.append("内心：" + inner)
    return "\n".join(lines)
