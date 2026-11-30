"""Personality-relevant memory: boundaries, promises, conflicts, preferences.

This is not a transcript store. It keeps the few lines that must stay consistent
with the persona, and recalls them by lexical overlap so the directive can cite
"you promised X at turn 12" without dragging the whole history in.

The file stays the source of truth (append-only JSONL); an in-process cache keyed
by (mtime, size) avoids re-reading it on every turn, and a per-session cap keeps
a long-running sidecar from growing without bound.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

from .redact import redact_text


def _tokens(text: str) -> List[str]:
    text = (text or "").strip()
    if len(text) < 2:
        return [text] if text else []
    return [text[i:i + 2] for i in range(len(text) - 1)]


# Only lines that can change future behaviour are worth keeping. Everything
# else is chat history, which the pet already stores in its own memory.json.
MEMORY_CUES = (
    "我答应", "我承诺", "我们说好", "我保证", "我不喜欢", "我讨厌",
    "不要", "不能", "记住", "别忘", "别催", "别这样", "别再说", "别生气",
    "以后", "上次", "约定", "边界",
)


def is_memorable(text: str) -> bool:
    value = (text or "").strip()
    return bool(value) and any(cue in value for cue in MEMORY_CUES)


class PersonalityMemory:
    def __init__(self, path: str | Path = "out/personality_memory.jsonl",
                 max_per_session: int = 200, max_total_rows: int = 5000) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.max_per_session = max(1, int(max_per_session))
        self.max_total_rows = max(1, int(max_total_rows))
        self._lock = threading.Lock()
        self._cache: Optional[Dict[str, List[Dict]]] = None
        self._stamp = None

    def _current_stamp(self):
        try:
            stat = os.stat(self.path)
            return (stat.st_mtime_ns, stat.st_size)
        except FileNotFoundError:
            return (0, 0)

    def _ensure_loaded(self) -> None:
        stamp = self._current_stamp()
        if self._cache is not None and stamp == self._stamp:
            return
        groups: Dict[str, List[Dict]] = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                groups.setdefault(str(row.get("session_id")), []).append(row)
        self._cache = groups
        self._stamp = stamp

    def _flush(self) -> None:
        rows = []
        for session_rows in (self._cache or {}).values():
            rows.extend(session_rows)
        self.path.write_text(
            "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + ("\n" if rows else ""),
            encoding="utf-8",
        )
        self._stamp = self._current_stamp()

    def _enforce_global_cap(self) -> int:
        total = sum(len(rows) for rows in (self._cache or {}).values())
        if total <= self.max_total_rows:
            return 0
        entries = []
        for session_id, rows in (self._cache or {}).items():
            for index, row in enumerate(rows):
                entries.append((str(row.get("ts", "")), session_id, index))
        entries.sort()
        drop = total - self.max_total_rows
        doomed = {(session_id, index) for _, session_id, index in entries[:drop]}
        removed = 0
        for session_id, rows in list(self._cache.items()):
            keep = [row for index, row in enumerate(rows) if (session_id, index) not in doomed]
            removed += len(rows) - len(keep)
            if keep:
                self._cache[session_id] = keep
            else:
                del self._cache[session_id]
        return removed

    def add(self, session_id: str, turn: int, text: str, behavior: str,
            tags: Optional[List[str]] = None) -> None:
        if not text:
            return
        text = redact_text(text)
        row = {"session_id": session_id, "turn": turn, "text": text,
               "behavior": behavior, "tags": tags or [],
               "ts": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        with self._lock:
            self._ensure_loaded()
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            rows = self._cache.setdefault(session_id, [])
            rows.append(row)
            if len(rows) > self.max_per_session:
                self._cache[session_id] = rows[-self.max_per_session:]
                self._flush()
            elif self._enforce_global_cap():
                self._flush()
            else:
                self._stamp = self._current_stamp()

    def recall(self, session_id: str, query: str, k: int = 3) -> List[Dict]:
        if not query:
            return []
        with self._lock:
            self._ensure_loaded()
            rows = list(self._cache.get(session_id, []))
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

    def prune(self, days: int) -> int:
        """Drop rows older than `days`; rows without a timestamp are kept."""
        if days <= 0:
            return 0
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        removed = 0
        with self._lock:
            self._ensure_loaded()
            for session_id, rows in list(self._cache.items()):
                keep = []
                for row in rows:
                    stamp = row.get("ts")
                    if not stamp:
                        keep.append(row)
                        continue
                    try:
                        when = datetime.fromisoformat(str(stamp))
                    except ValueError:
                        keep.append(row)
                        continue
                    if when.tzinfo is None:
                        when = when.replace(tzinfo=timezone.utc)
                    if when < cutoff:
                        removed += 1
                    else:
                        keep.append(row)
                if keep:
                    self._cache[session_id] = keep
                else:
                    del self._cache[session_id]
            if removed:
                self._flush()
        return removed

    def size(self, session_id: Optional[str] = None) -> int:
        with self._lock:
            self._ensure_loaded()
            if session_id:
                return len(self._cache.get(session_id, []))
            return sum(len(rows) for rows in self._cache.values())
