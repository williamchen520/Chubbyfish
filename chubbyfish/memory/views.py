"""Bounded memory views: L0 signpost, L1 essence, L2 full record.

Views are projections over the same memory row.  They are intentionally a
rendering concern; the row remains the single source of truth.
"""

from __future__ import annotations

from typing import Dict, Iterable, List

from .anchors import extract_anchors


def _clip(text: str, limit: int) -> str:
    value = " ".join(str(text or "").split())
    if limit <= 0 or len(value) <= limit:
        return value
    return value[: max(0, limit - 1)].rstrip() + "…"


def render_memory_row(row: Dict, depth: str = "L1", max_chars: int = 180,
                      include_behavior: bool = True) -> str:
    depth = str(depth or "L1").upper()
    turn = row.get("turn", "?")
    behavior = str(row.get("behavior") or "")
    guard = " [安全约束]" if row.get("safety_guard") else ""
    if depth == "L0":
        memory_id = str(row.get("memory_id") or row.get("memory_key") or f"turn-{turn}")
        return f"- 第{turn}轮：#{memory_id[:16]} {behavior}{guard}".rstrip()
    full_text = str(row.get("text", ""))
    text = full_text
    if depth == "L1":
        text = _clip(text, max(1, int(max_chars)))
        # Keep hard facts even when the prose snippet is truncated.
        missing_anchors = [
            anchor for anchor in extract_anchors(full_text)
            if anchor not in text.lower()
        ]
        if missing_anchors:
            text += " [锚点: " + " ".join(missing_anchors[:4]) + "]"
    line = f"- 第{turn}轮：{text}"
    if behavior and include_behavior:
        line += f" → {behavior}"
    return line + guard


def render_memory_rows(rows: Iterable[Dict], depth: str = "L1",
                       max_chars: int = 180) -> List[str]:
    return [render_memory_row(row, depth=depth, max_chars=max_chars) for row in rows]
