"""Optional StructMem-style event binding for Chubbyfish.

This module is intentionally outside ``PersonalityEngine.step``.  It adds a
higher-memory layer without changing the decision path:

    one interaction
      -> factual + relational extraction
      -> rows sharing one event_id
      -> periodic summary over an older time window

The engine remains usable if this module is never instantiated.  Extraction and
summarisation are injected callables so tests and local models do not need a
network or a specific LLM client.
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence

from .store import PersonalityMemory
from .. import embedding as embedding_module
from .tokens import _tokens, is_synthetic_prompt


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _event_id(session_id: str, turn: int, text: str) -> str:
    raw = f"{session_id}|{int(turn)}|{text}".encode("utf-8")
    return "sm_" + hashlib.sha256(raw).hexdigest()[:24]


def _row_time(row: Mapping[str, Any]) -> float:
    value = row.get("created_at")
    if isinstance(value, (int, float)):
        return float(value)
    stamp = str(row.get("ts", ""))
    try:
        return datetime.fromisoformat(stamp).timestamp()
    except ValueError:
        return 0.0


def _iso_time(value: float) -> str:
    try:
        return datetime.fromtimestamp(value, tz=timezone.utc).isoformat(timespec="seconds")
    except (OverflowError, OSError, ValueError):
        return ""


def _clean_items(
    raw: Any,
    entry_type: str,
) -> List[Dict[str, str]]:
    """Normalise an extractor result into ``{text, entry_type, occurred_at}``."""
    if isinstance(raw, str):
        raw = [raw]
    items: List[Dict[str, str]] = []
    for item in raw or []:
        if isinstance(item, str):
            text = item
            occurred_at = ""
        elif isinstance(item, Mapping):
            text = str(item.get("text") or item.get("fact") or item.get("relation") or "")
            occurred_at = str(item.get("occurred_at") or "")
        else:
            continue
        text = text.strip()
        if not text:
            continue
        items.append({
            "text": text,
            "entry_type": entry_type,
            "occurred_at": occurred_at,
        })
    return items


def _normalise_extraction(result: Any) -> List[Dict[str, str]]:
    if result is None:
        return []
    if isinstance(result, Mapping):
        items: List[Dict[str, str]] = []
        items.extend(_clean_items(result.get("factual"), "factual"))
        items.extend(_clean_items(result.get("relational"), "relational"))
        return items
    if isinstance(result, Iterable) and not isinstance(result, (str, bytes)):
        return _clean_items(list(result), "factual")
    return []


class SummaryStore:
    """Small JSONL store for cross-event summaries.

    The summary layer is deliberately separate from personality_memory.jsonl:
    it must not enter ACT-R activation, and it can be rebuilt or dropped
    without touching the decision memory.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _load(self) -> List[Dict[str, Any]]:
        if not self.path.exists():
            return []
        rows = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict):
                rows.append(row)
        return rows

    def append(self, row: Dict[str, Any]) -> None:
        with self._lock:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    def list(self, session_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._load()
        return [row for row in rows if str(row.get("session_id")) == str(session_id)]

    def covered_event_ids(self, session_id: str) -> set[str]:
        covered: set[str] = set()
        for row in self.list(session_id):
            if str(row.get("status") or "fresh") == "stale":
                continue
            for event_id in row.get("covered_event_ids") or []:
                covered.add(str(event_id))
        return covered

    def search(self, session_id: str, query: str, limit: int = 3) -> List[Dict[str, Any]]:
        q = set(_tokens(query))
        if not q:
            return []
        scored = []
        for row in self.list(session_id):
            if str(row.get("status") or "fresh") == "stale":
                continue
            tokens = set(_tokens(str(row.get("text", ""))))
            overlap = len(q & tokens)
            if not overlap:
                continue
            score = overlap / (len(q | tokens) or 1)
            scored.append((score, str(row.get("created_at", "")), row))
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [row for _, _, row in scored[:max(1, int(limit))]]


    def invalidate(self, session_id: str, event_ids: Sequence[str], reason: str = "source_changed") -> int:
        """Mark summaries that cover changed events as stale."""
        wanted = {str(event_id) for event_id in event_ids if event_id}
        if not wanted:
            return 0
        with self._lock:
            rows = self._load()
            changed = 0
            for row in rows:
                if str(row.get("session_id")) != str(session_id):
                    continue
                if str(row.get("status") or "fresh") == "stale":
                    continue
                covered = {str(item) for item in row.get("covered_event_ids") or []}
                if covered & wanted:
                    row["status"] = "stale"
                    row["invalidated_at"] = _utc_iso()
                    row["stale_reason"] = str(reason)
                    changed += 1
            if changed:
                self.path.write_text(
                    "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
                    encoding="utf-8",
                )
            return changed

@dataclass
class StructMem:
    """Event binding + periodic consolidation around a PersonalityMemory.

    ``extractor(text) -> {"factual": [...], "relational": [...]}``
    ``summarizer(buffer_events, seed_events) -> str``
    """

    memory: PersonalityMemory
    summaries_path: Optional[str | Path] = None
    extractor: Optional[Callable[[str], Any]] = None
    summarizer: Optional[Callable[[Sequence[Dict[str, Any]], Sequence[Dict[str, Any]]], str]] = None
    summary_window_seconds: float = 3600.0
    max_events_per_window: int = 20
    top_k_seeds: int = 8
    summary_k: int = 3
    min_events: int = 2
    max_summary_chars: int = 320
    default_tier: Optional[str] = None
    stm_ttl_seconds: float = 259200.0
    embedding_cfg: Optional[Dict[str, Any]] = None
    source_kind: str = "inferred"
    confidence: float = 0.65
    autobio_level: str = "specific"
    candidate_mode: bool = False
    _lock: threading.RLock = field(default_factory=threading.RLock, init=False, repr=False)

    def __post_init__(self) -> None:
        path = self.summaries_path or self.memory.path.with_name("memory_summaries.jsonl")
        self.summary_store = SummaryStore(path)

    def invalidate_summaries(self, session_id: str, event_ids: Sequence[str],
                             reason: str = "source_changed") -> int:
        return self.summary_store.invalidate(session_id, event_ids, reason)

    # -- write ---------------------------------------------------------

    def record(
        self,
        session_id: str,
        turn: int,
        text: str,
        *,
        behavior: str = "deliberate",
        occurred_at: Optional[str] = None,
        person_id: Optional[str] = None,
        source_message_id: Optional[str] = None,
        importance: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Extract one message into fact/relation rows sharing an event_id."""
        text = str(text or "").strip()
        if not text:
            return {"event_id": "", "entries": [], "reason": "empty_text"}
        if is_synthetic_prompt(text):
            return {"event_id": "", "entries": [], "reason": "synthetic_prompt"}
        event_id = _event_id(session_id, turn, text)
        existing = self.event_rows(session_id, event_id)
        if existing:
            return {"event_id": event_id, "entries": existing, "reason": "already_recorded"}

        if self.extractor is None:
            extracted = [{"text": text, "entry_type": "factual", "occurred_at": occurred_at or ""}]
        else:
            extracted = _normalise_extraction(self.extractor(text))
        if not extracted:
            extracted = [{"text": text, "entry_type": "factual", "occurred_at": occurred_at or ""}]

        tier = self.default_tier
        expires_at = ""
        if tier == "stm":
            ttl = max(60.0, float(self.stm_ttl_seconds))
            expires_at = (
                datetime.now(timezone.utc) + timedelta(seconds=ttl)
            ).isoformat(timespec="seconds")
        vectors = embedding_module.embed_texts(
            self.embedding_cfg or {},
            [str(item["text"]) for item in extracted],
        ) if self.embedding_cfg else [None] * len(extracted)
        entries = []
        for index, item in enumerate(extracted):
            entry_type = str(item.get("entry_type") or "factual")
            if entry_type not in ("factual", "relational"):
                entry_type = "factual"
            row = self.memory.add(
                session_id,
                int(turn),
                str(item["text"]),
                behavior,
                tags=["structmem", entry_type],
                importance=importance,
                memory_id=f"{event_id}:{entry_type}:{index}",
                person_id=person_id,
                event_id=event_id,
                entry_type=entry_type,
                occurred_at=str(item.get("occurred_at") or occurred_at or ""),
                source_message_id=source_message_id,
                tier=tier,
                expires_at=expires_at,
                source_kind=self.source_kind,
                confidence=self.confidence,
                validated=False,
                autobio_level=self.autobio_level,
                embedding=vectors[index] if index < len(vectors) else None,
                embedding_model=str((self.embedding_cfg or {}).get("model") or ""),
                status=("candidate" if self.candidate_mode else None),
            )
            if row:
                entries.append(row)
        return {
            "event_id": event_id,
            "entries": entries,
            "counts": {
                "factual": sum(1 for row in entries if row.get("entry_type") == "factual"),
                "relational": sum(1 for row in entries if row.get("entry_type") == "relational"),
            },
        }

    # -- read ----------------------------------------------------------

    def _session_rows(self, session_id: str) -> List[Dict[str, Any]]:
        with self.memory._lock:
            self.memory._ensure_loaded()
            rows = list(self.memory._cache.get(session_id, []))
        return [dict(row) for row in rows if row.get("event_id")]

    def event_rows(self, session_id: str, event_id: str) -> List[Dict[str, Any]]:
        return [
            row for row in self._session_rows(session_id)
            if str(row.get("event_id")) == str(event_id)
        ]

    def event_groups(self, session_id: str) -> Dict[str, List[Dict[str, Any]]]:
        groups: Dict[str, List[Dict[str, Any]]] = {}
        for row in self._session_rows(session_id):
            if str(row.get("status", "active")) != "active":
                continue
            groups.setdefault(str(row["event_id"]), []).append(row)
        for rows in groups.values():
            rows.sort(key=_row_time)
        return groups

    # -- consolidation -------------------------------------------------

    def consolidate(
        self,
        session_id: str,
        *,
        window_seconds: Optional[float] = None,
        now: Optional[float] = None,
        summarizer: Optional[Callable[[Sequence[Dict[str, Any]], Sequence[Dict[str, Any]]], str]] = None,
    ) -> Dict[str, Any]:
        """Summarise the oldest uncovered event window.

        Seeds are restricted to events strictly earlier than the buffer.  That
        is the correction to LightMem's default ``retrieval_scope="global"``,
        which can pull future events into a summary.
        """
        del now  # kept in the signature for deterministic callers
        window = float(self.summary_window_seconds if window_seconds is None else window_seconds)
        groups = self.event_groups(session_id)
        covered = self.summary_store.covered_event_ids(session_id)
        pending = [
            (event_id, rows) for event_id, rows in groups.items()
            if event_id not in covered
        ]
        pending.sort(key=lambda item: _row_time(item[1][0]))
        if len(pending) < max(1, int(self.min_events)):
            return {"created": 0, "reason": "not_enough_events", "pending": len(pending)}

        start = _row_time(pending[0][1][0])
        buffer = []
        for event_id, rows in pending:
            if window > 0 and _row_time(rows[0]) > start + window:
                break
            buffer.append((event_id, rows))
            if len(buffer) >= max(1, int(self.max_events_per_window)):
                break
        if len(buffer) < max(1, int(self.min_events)):
            return {"created": 0, "reason": "not_enough_in_window", "pending": len(pending)}

        buffer_ids = {event_id for event_id, _ in buffer}
        buffer_start = _row_time(buffer[0][1][0])
        buffer_text = "\n".join(
            str(row.get("text", ""))
            for _, rows in buffer for row in rows
            if str(row.get("text", "")).strip()
        )
        q = set(_tokens(buffer_text))
        seeds = []
        for event_id, rows in groups.items():
            if event_id in buffer_ids:
                continue
            if _row_time(rows[0]) >= buffer_start:
                continue
            text = "\n".join(str(row.get("text", "")) for row in rows)
            tokens = set(_tokens(text))
            overlap = len(q & tokens)
            if overlap:
                seeds.append((overlap / (len(q | tokens) or 1), event_id, rows))
        seeds.sort(key=lambda item: item[0], reverse=True)
        seed_groups = [rows for _, _, rows in seeds[:max(0, int(self.top_k_seeds))]]

        callback = summarizer or self.summarizer
        if callback is None:
            summary_text = f"{_iso_time(_row_time(buffer[0][1][0]))} 至 " \
                           f"{_iso_time(_row_time(buffer[-1][1][-1]))}：" + buffer_text
        else:
            summary_text = str(callback(
                [row for _, rows in buffer for row in rows],
                [row for rows in seed_groups for row in rows],
            ) or "").strip()
        if not summary_text:
            summary_text = buffer_text
        summary_text = summary_text[:max(40, int(self.max_summary_chars))]
        event_ids = [event_id for event_id, _ in buffer]
        seed_ids = [str(rows[0].get("event_id")) for rows in seed_groups if rows]
        summary_id = "sms_" + hashlib.sha256(
            (session_id + "|" + "|".join(event_ids)).encode("utf-8")
        ).hexdigest()[:24]
        row = {
            "summary_id": summary_id,
            "session_id": session_id,
            "turn": int(buffer[-1][1][-1].get("turn", 0) or 0),
            "text": summary_text,
            "source_kind": "summary",
            "confidence": 0.6,
            "validated": False,
            "autobio_level": "general",
            "event_ids": event_ids,
            "covered_event_ids": event_ids,
            "seed_event_ids": seed_ids,
            "time_range": {
                "start": _iso_time(_row_time(buffer[0][1][0])),
                "end": _iso_time(_row_time(buffer[-1][1][-1])),
            },
            "created_at": _utc_iso(),
            "version": 1,
            "method": "injected" if callback is not None else "extractive",
        }
        self.summary_store.append(row)
        return {"created": 1, "summary": row, "covered_events": len(event_ids)}

    def summarize_all(self, session_id: str, *, max_rounds: int = 100) -> Dict[str, Any]:
        created = 0
        for _ in range(max(1, int(max_rounds))):
            result = self.consolidate(session_id)
            if not result.get("created"):
                break
            created += 1
        return {"created": created}

    # -- retrieval -----------------------------------------------------

    def recall(
        self,
        session_id: str,
        query: str,
        *,
        k: int = 5,
        summary_k: Optional[int] = None,
        current_turn: Optional[int] = None,
        person_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        base = self.memory.recall(
            session_id, query, k=k, current_turn=current_turn, person_id=person_id,
        )
        expanded: List[Dict[str, Any]] = []
        seen_memory_ids: set[str] = set()
        seen_events: set[str] = set()
        for row in base:
            event_id = str(row.get("event_id") or "")
            candidates = self.event_rows(session_id, event_id) if event_id else [row]
            if event_id and event_id in seen_events:
                continue
            seen_events.add(event_id)
            for item in candidates:
                memory_id = str(item.get("memory_id") or "")
                if memory_id and memory_id in seen_memory_ids:
                    continue
                if memory_id:
                    seen_memory_ids.add(memory_id)
                expanded.append(item)
        summaries = self.summary_store.search(
            session_id, query, limit=self.summary_k if summary_k is None else summary_k,
        )
        return {"entries": expanded, "summaries": summaries, "query": query}

    def format_context(self, result: Mapping[str, Any]) -> str:
        lines = ["事件记忆："]
        for row in result.get("entries") or []:
            kind = row.get("entry_type") or "factual"
            text = str(row.get("text", ""))
            if text:
                lines.append(f"- [{kind}] {text}")
        summaries = result.get("summaries") or []
        if summaries:
            lines.append("跨事件摘要：")
            for row in summaries:
                text = str(row.get("text", ""))
                if text:
                    lines.append(f"- {text}")
        return "\n".join(lines)


_RELATION_CUES = (
    (r"谢谢|感谢|谢啦|辛苦了", "用户表达了感谢"),
    (r"对不起|抱歉|不好意思", "用户表达了歉意"),
    (r"加油|别怕|我在|陪你|抱抱|安慰|辛苦", "用户给予了安慰或支持"),
    (r"喜欢你|爱你|想你|舍不得", "用户表达了亲近"),
    (r"不行|不可以|不要|别碰|停|边界", "用户设定了边界"),
    (r"答应|承诺|保证|说好|约定", "用户作出了承诺"),
    (r"对不起|抱歉", "用户表达了歉意"),
)


def heuristic_extract(text: str) -> Dict[str, Any]:
    """Dependency-free fallback extractor.

    It is intentionally conservative: one factual row for the cleaned text and
    natural-language relation rows only when an explicit cue is present.  An
    LLM extractor can replace it by passing another callable to StructMem.
    """
    import re

    cleaned = re.sub(r"[（(][^）)]{1,80}[）)]", " ", str(text or ""))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return {"factual": [], "relational": []}
    clauses = [part.strip(" ，,、") for part in re.split(r"[。！？!?；;\n]+", cleaned)]
    factual = [part for part in clauses if part][:6] or [cleaned]
    relations = []
    seen = set()
    for pattern, phrase in _RELATION_CUES:
        if re.search(pattern, cleaned) and phrase not in seen:
            seen.add(phrase)
            relations.append(phrase)
    return {"factual": factual, "relational": relations}


def heuristic_summarizer(buffer_events: Sequence[Dict[str, Any]],
                         seed_events: Sequence[Dict[str, Any]]) -> str:
    """Extractive fallback summary; no model call, no invented facts."""
    def unique_texts(rows: Sequence[Dict[str, Any]]) -> List[str]:
        out: List[str] = []
        for row in rows:
            text = str(row.get("text", "")).strip()
            if text and text not in out:
                out.append(text)
        return out

    parts = unique_texts(buffer_events)
    seeds = unique_texts(seed_events)
    if seeds:
        parts.append("此前相关：" + "；".join(seeds[:3]))
    return "；".join(parts)
