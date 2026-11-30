"""Personality-relevant memory: boundaries, promises, conflicts, preferences.

This is not a transcript store. It keeps the few lines that must stay consistent
with the persona, and recalls them by lexical overlap so the directive can cite
"you promised X at turn 12" without dragging the whole history in.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional


def _tokens(text: str) -> List[str]:
    text = (text or "").strip()
    if len(text) < 2:
        return [text] if text else []
    return [text[i:i + 2] for i in range(len(text) - 1)]


class PersonalityMemory:
    def __init__(self, path: str | Path = "out/personality_memory.jsonl") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def add(self, session_id: str, turn: int, text: str, behavior: str,
            tags: Optional[List[str]] = None) -> None:
        if not text:
            return
        row = {"session_id": session_id, "turn": turn, "text": text,
               "behavior": behavior, "tags": tags or []}
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    def _rows(self, session_id: str) -> List[Dict]:
        if not self.path.exists():
            return []
        rows = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("session_id") == session_id:
                rows.append(row)
        return rows

    def recall(self, session_id: str, query: str, k: int = 3) -> List[Dict]:
        rows = self._rows(session_id)
        if not rows:
            return []
        q = set(_tokens(query))
        scored = []
        for row in rows:
            t = set(_tokens(row.get("text", "")))
            overlap = len(q & t)
            union = len(q | t) or 1
            score = overlap / union
            scored.append((score, row.get("turn", 0), row))
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [row for score, _, row in scored[:k] if score > 0]

    def size(self, session_id: Optional[str] = None) -> int:
        if session_id:
            return len(self._rows(session_id))
        if not self.path.exists():
            return 0
        return sum(1 for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip())
