"""Personality-relevant memory store: JSONL persistence, caps and recall facade."""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import random
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

from ..crypto import decrypt_text, encrypt_text, load_key
from ..redact import redact_text
from . import activated, consolidation, context as context_module, ftt
from .anchors import anchor_hits, extract_anchors, hash_anchors, row_anchor_hashes
from .audit import MemoryAuditLedger
from .search import MemorySearchIndex
from .efficacy import MemoryEfficacyLedger
from .tokens import RECALL_WEIGHTS, RECENCY_DECAY, _tokens, is_synthetic_prompt, memory_importance


def _decode_row(row: Dict) -> Dict:
    text = row.get("text")
    if isinstance(text, str):
        decoded = decrypt_text(text)
        if decoded != text:
            row = dict(row)
            row["text"] = decoded
    return row


def _encode_row(row: Dict) -> Dict:
    text = row.get("text")
    if isinstance(text, str):
        encoded = encrypt_text(text)
        if encoded != text:
            row = dict(row)
            row["text"] = encoded
    return row


def _active(row: Dict) -> bool:
    return str(row.get("status", "active")) == "active"


def _text_hash(text: str) -> str:
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()


def _content_address(session_id: str, turn: int, text: str) -> str:
    raw = f"{session_id}|{int(turn)}|{text}".encode("utf-8")
    return "ep_" + hashlib.sha256(raw).hexdigest()[:24]


def _integrity_key(create: bool = False) -> bytes:
    try:
        key = load_key(create=create)
    except Exception:
        key = None
    return key or b""


def _payload_mac(memory_id: str, turn: int, ts: str, text_hash: str,
                 key: Optional[bytes] = None,
                 event_id: str = "", entry_type: str = "",
                 occurred_at: str = "", source_message_id: str = "",
                 tier: str = "", expires_at: str = "",
                 source_kind: str = "", confidence: str = "",
                 validated: str = "", autobio_level: str = "",
                 anchor_hashes: Optional[List[str]] = None,
                 safety_guard: str = "") -> str:
    message = f"{memory_id}|{int(turn)}|{ts}|{text_hash}"
    # Each optional group is appended only when present, so rows written by an
    # older release keep their original HMAC preimage.
    event_extras = (event_id, entry_type, occurred_at, source_message_id)
    tier_extras = (tier, expires_at)
    provenance = (source_kind, confidence, validated, autobio_level)
    if any(event_extras):
        message += "|" + "|".join(event_extras)
    if any(tier_extras):
        message += "|" + "|".join(tier_extras)
    if any(provenance):
        message += "|" + "|".join(provenance)
    if anchor_hashes:
        message += "|anchors:" + ",".join(str(value) for value in anchor_hashes)
    if safety_guard:
        message += "|safety:" + safety_guard
    return hmac.new(key or b"", message.encode("utf-8"), hashlib.sha256).hexdigest()


class PersonalityMemory:
    def __init__(self, path: str | Path = "out/personality_memory.jsonl",
                 max_per_session: int = 200, max_total_rows: int = 5000,
                 audit_path: Optional[str | Path] = None,
                 efficacy_path: Optional[str | Path] = None,
                 ftt_cfg: Optional[Dict] = None) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.max_per_session = max(1, int(max_per_session))
        self.max_total_rows = max(1, int(max_total_rows))
        self.audit_path = Path(audit_path) if audit_path else self.path.with_name("memory_audit.jsonl")
        self._audit = MemoryAuditLedger(self.audit_path)
        self.efficacy_path = Path(efficacy_path) if efficacy_path else self.path.with_name("memory_efficacy.jsonl")
        self._efficacy = MemoryEfficacyLedger(self.efficacy_path)
        self.configure_ftt(ftt_cfg or {})
        self._lock = threading.Lock()
        self._cache: Optional[Dict[str, List[Dict]]] = None
        self._stamp = None
        self._fts_index: Optional[MemorySearchIndex] = None
        self._fts_signature = None

    def _current_stamp(self):
        try:
            stat = os.stat(self.path)
            return (stat.st_mtime_ns, stat.st_size)
        except FileNotFoundError:
            return (0, 0)

    def configure_ftt(self, cfg: Optional[Dict]) -> None:
        cfg = cfg or {}
        self.ftt_enabled = bool(cfg.get("enabled", False))
        self.ftt_ttl_turns = max(1, int(cfg.get("verbatim_ttl_turns", 12)))

    def configure_context(self, cfg: Optional[Dict]) -> None:
        cfg = cfg or {}
        self.context_enabled = bool(cfg.get("enabled", False))
        self.context_weight = max(0.0, float(cfg.get("weight", 0.2)))

    def configure_rif(self, cfg: Optional[Dict]) -> None:
        cfg = cfg or {}
        self.rif_enabled = bool(cfg.get("enabled", False))
        self.rif_window = max(1, int(cfg.get("window_turns", 6)))
        self.rif_threshold = max(0.0, min(1.0, float(cfg.get("similarity", 0.25))))
        self.rif_penalty = max(0.0, float(cfg.get("penalty", 0.3)))

    def _mark_rif(self, session_id: str, selected: List[Dict],
                  current_turn: Optional[int]) -> int:
        if not getattr(self, "rif_enabled", False) or current_turn is None or not selected:
            return 0
        selected_ids = {str(row.get("memory_id")) for row in selected}
        selected_tokens = [set(_tokens(row.get("text", ""))) for row in selected]
        marked = 0
        with self._lock:
            self._ensure_loaded()
            for row in self._cache.get(session_id, []):
                if str(row.get("memory_id")) in selected_ids or not _active(row):
                    continue
                tokens = set(_tokens(row.get("text", "")))
                best = max((len(tokens & other) / len(tokens | other)
                            for other in selected_tokens if (tokens or other)), default=0.0)
                if best >= getattr(self, "rif_threshold", 0.25):
                    row["rif_until"] = int(current_turn) + int(getattr(self, "rif_window", 6))
                    row["rif_penalty"] = round(float(getattr(self, "rif_penalty", 0.3)), 6)
                    marked += 1
                    try:
                        self._audit.append("rif", row)
                    except Exception:
                        pass
            if marked:
                self._flush()
        return marked

    def configure_zeigarnik(self, cfg: Optional[Dict]) -> None:
        cfg = cfg or {}
        self.zeigarnik_enabled = bool(cfg.get("enabled", False))
        self.zeigarnik_boost = float(cfg.get("boost", 0.4))

    def configure_tagging(self, cfg: Optional[Dict]) -> None:
        cfg = cfg or {}
        self.tagging_enabled = bool(cfg.get("enabled", False))
        self.tag_weak_importance = float(cfg.get("weak_importance", 6.0))
        self.tag_window_turns = max(1, int(cfg.get("window_turns", 4)))
        self.capture_arousal = max(0.0, min(1.0, float(cfg.get("arousal_threshold", 0.6))))
        self.capture_boost = max(0.0, float(cfg.get("boost", 1.0)))

    def _ftt_view(self, rows: List[Dict], current_turn: Optional[int]) -> List[Dict]:
        if not getattr(self, "ftt_enabled", False):
            return list(rows)
        return ftt.apply_view(rows, current_turn)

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
                if "access_turns" not in row:
                    row["access_turns"] = [int(row.get("turn", 0))]
                groups.setdefault(str(row.get("session_id")), []).append(_decode_row(row))
        self._cache = groups
        self._stamp = stamp

    def _flush(self) -> None:
        rows = []
        for session_rows in (self._cache or {}).values():
            rows.extend(_encode_row(row) for row in session_rows)
        self.path.write_text(
            "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + ("\n" if rows else ""),
            encoding="utf-8",
        )
        self._stamp = self._current_stamp()

    def close_loop(self, session_id: str, memory_id: str,
                   current_turn: Optional[int] = None) -> Optional[Dict]:
        with self._lock:
            self._ensure_loaded()
            for row in self._cache.get(session_id, []):
                if str(row.get("memory_id")) != str(memory_id):
                    continue
                row["loop_status"] = "closed"
                row["loop_closed_at"] = int(current_turn) if current_turn is not None else 0
                self._flush()
                try:
                    self._audit.append("close_loop", row)
                except Exception:
                    pass
                return row
        return None

    def list_open_loops(self, session_id: str) -> List[Dict]:
        with self._lock:
            self._ensure_loaded()
            return [dict(row) for row in self._cache.get(session_id, [])
                    if row.get("loop_status") == "open"]

    def capture(self, session_id: str, turn: int, arousal: float,
                threshold: Optional[float] = None,
                boost: Optional[float] = None) -> List[Dict]:
        """Retroactively strengthen weak memories tagged inside the window."""
        threshold = self.capture_arousal if threshold is None else float(threshold)
        boost = self.capture_boost if boost is None else float(boost)
        if float(arousal) < float(threshold):
            return []
        captured = []
        with self._lock:
            self._ensure_loaded()
            for row in self._cache.get(session_id, []):
                if not _active(row):
                    continue
                until = row.get("tagged_until")
                if until is None or int(until) < int(turn) or row.get("captured_at") is not None:
                    continue
                before = float(row.get("importance", 5.0))
                row["importance"] = round(min(10.0, before + boost), 4)
                row["captured_at"] = int(turn)
                row["capture_arousal"] = round(float(arousal), 4)
                captured.append({
                    "memory_id": row.get("memory_id"),
                    "before": before,
                    "after": row["importance"],
                    "tagged_until": int(until),
                })
                try:
                    self._audit.append("capture", row, extra={"arousal": round(float(arousal), 4)})
                except Exception:
                    pass
            if captured:
                self._flush()
        return captured

    def sleep(self, decay: float = 0.97, min_offset: float = -10.0) -> Dict:
        """Apply one SHY down-scaling step to every row's activation offset."""
        k = max(0.01, min(0.999, float(decay)))
        delta = math.log(k)
        count = 0
        with self._lock:
            self._ensure_loaded()
            for sid, rows in (self._cache or {}).items():
                for row in rows:
                    current = float(row.get("sleep_offset", 0.0) or 0.0)
                    row["sleep_offset"] = round(max(float(min_offset), current + delta), 6)
                    count += 1
                    try:
                        self._audit.append("sleep", row, extra={"k": k})
                    except Exception:
                        pass
            if count:
                self._flush()
        return {"rows": count, "k": k, "delta": round(delta, 6)}

    def _resign_row(self, row: Dict, key: bytes) -> None:
        row["text_hash"] = _text_hash(str(row.get("text", "")))
        row["payload_mac"] = _payload_mac(
            str(row.get("memory_id", "")), int(row.get("turn", 0)),
            str(row.get("ts", "")), row["text_hash"], key,
            event_id=str(row.get("event_id") or ""),
            entry_type=str(row.get("entry_type") or ""),
            occurred_at=str(row.get("occurred_at") or ""),
            source_message_id=str(row.get("source_message_id") or ""),
            tier=str(row.get("tier") or ""),
            expires_at=str(row.get("expires_at") or ""),
            source_kind=str(row.get("source_kind") or ""),
            confidence=str(row.get("confidence") or ""),
            validated=str(row.get("validated") or ""),
            autobio_level=str(row.get("autobio_level") or ""),
                    anchor_hashes=row.get("anchor_hashes") if isinstance(row.get("anchor_hashes"), list) else None,
                    safety_guard=str(row.get("safety_guard") or ""),
        )

    def tier_maintenance(self, session_id: Optional[str] = None,
                         cfg: Optional[Dict] = None) -> Dict:
        """Expire STM rows and promote eligible STM to LTM.

        The operation is deterministic and idempotent.  Archived rows are kept
        for audit; normal recall skips them through ``status``.
        """
        tier_cfg = dict(cfg or {})
        if not tier_cfg.get("enabled", False):
            return {"enabled": False, "promoted": 0, "archived": 0}
        now = time.time()
        min_importance = float(tier_cfg.get("promote_min_importance", 7.0))
        min_accesses = int(tier_cfg.get("promote_min_accesses", 2))
        promote_loop = bool(tier_cfg.get("promote_loop", True))
        key = _integrity_key(create=True)
        promoted = 0
        archived = 0
        archived_event_ids: List[str] = []
        with self._lock:
            self._ensure_loaded()
            for sid, rows in (self._cache or {}).items():
                if session_id is not None and sid != session_id:
                    continue
                for row in rows:
                    tier = str(row.get("tier") or "")
                    if tier not in ("stm", "working"):
                        continue
                    expires = str(row.get("expires_at") or "")
                    expired = False
                    if expires:
                        try:
                            when = datetime.fromisoformat(expires)
                            if when.tzinfo is None:
                                when = when.replace(tzinfo=timezone.utc)
                            expired = when.timestamp() <= now
                        except ValueError:
                            expired = False
                    if expired:
                        row["tier"] = "archive"
                        row["status"] = "archived"
                        row["archived_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                        row["archive_reason"] = "stm_expired"
                        if row.get("event_id"):
                            archived_event_ids.append(str(row["event_id"]))
                        self._resign_row(row, key)
                        archived += 1
                        continue
                    accesses = len(row.get("access_turns") or [])
                    eligible = (
                        float(row.get("importance", 0.0) or 0.0) >= min_importance
                        or accesses >= min_accesses
                        or (promote_loop and row.get("loop_status") == "open")
                    )
                    if eligible:
                        row["tier"] = "ltm"
                        row.pop("expires_at", None)
                        row["promoted_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                        row["promoted_from"] = "stm"
                        self._resign_row(row, key)
                        promoted += 1
            if promoted or archived:
                self._flush()
        return {
            "enabled": True,
            "promoted": promoted,
            "archived": archived,
            "archived_event_ids": archived_event_ids,
            "min_importance": min_importance,
            "min_accesses": min_accesses,
        }

    @staticmethod
    def _trim_rows(rows: List[Dict], limit: int) -> List[Dict]:
        """Trim rows while protecting long-term/working entries.

        The old cap simply kept the newest rows, which could evict a durable
        commitment in favour of recent chatter.  Protected tiers are dropped
        only when no unprotected row remains.
        """
        limit = max(1, int(limit))
        if len(rows) <= limit:
            return rows
        protected = {"ltm", "working"}

        def is_protected(row: Dict) -> bool:
            return str(row.get("tier") or "") in protected

        keep = list(rows)
        while len(keep) > limit:
            candidates = [index for index, row in enumerate(keep) if not is_protected(row)]
            if not candidates:
                candidates = list(range(len(keep)))
            candidates.sort(key=lambda index: (str(keep[index].get("ts", "")),
                                               int(keep[index].get("turn", 0))))
            del keep[candidates[0]]
        return keep

    def _enforce_global_cap(self) -> int:
        total = sum(len(rows) for rows in (self._cache or {}).values())
        if total <= self.max_total_rows:
            return 0
        entries = []
        for session_id, rows in (self._cache or {}).items():
            for index, row in enumerate(rows):
                protected = str(row.get("tier") or "") in {"ltm", "working"}
                entries.append((1 if protected else 0, str(row.get("ts", "")), session_id, index))
        entries.sort()
        drop = total - self.max_total_rows
        doomed = {(session_id, index) for _, _, session_id, index in entries[:drop]}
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
            tags: Optional[List[str]] = None,
            importance: Optional[float] = None,
            admission: Optional[Dict] = None,
            memory_key: Optional[str] = None,
            memory_id: Optional[str] = None,
            affect_tag: Optional[Dict[str, float]] = None,
            kind: Optional[str] = None,
            embedding: Optional[List[float]] = None,
            embedding_model: Optional[str] = None,
            person_id: Optional[str] = None,
            context: Optional[Dict] = None,
            event_id: Optional[str] = None,
            entry_type: Optional[str] = None,
            occurred_at: Optional[str] = None,
            source_message_id: Optional[str] = None,
            tier: Optional[str] = None,
            expires_at: Optional[str] = None,
            source_kind: Optional[str] = None,
            confidence: Optional[float] = None,
            validated: Optional[bool] = None,
            autobio_level: Optional[str] = None,
            anchors: Optional[List[str]] = None,
            safety_guard: Optional[bool] = None,
            status: Optional[str] = None) -> Optional[Dict]:
        if not text or is_synthetic_prompt(text):
            return None
        text = redact_text(text)
        row_status = str(status or "active")
        if row_status not in {"active", "candidate"}:
            raise ValueError(f"unsupported memory status: {row_status!r}")
        now = time.time()
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        row = {"session_id": session_id, "turn": turn, "text": text,
               "behavior": behavior, "tags": tags or [],
               "importance": round(float(importance if importance is not None else memory_importance(text)), 2),
               "access_turns": [int(turn)],
               "access_times": [round(now, 6)],
               "created_at": round(now, 6),
               "memory_id": memory_id or _content_address(session_id, turn, text),
               "status": row_status,
               "ts": stamp}
        if (getattr(self, "zeigarnik_enabled", False)
                and isinstance(admission, dict)
                and admission.get("forced_reason") == "promise_contract"):
            row["loop_status"] = "open"
            row["loop_boost"] = round(float(getattr(self, "zeigarnik_boost", 0.4)), 6)
            row["loop_opened_at"] = int(turn)
        if getattr(self, "tagging_enabled", False) and float(row["importance"]) < float(getattr(self, "tag_weak_importance", 6.0)):
            row["tagged_at"] = int(turn)
            row["tagged_until"] = int(turn) + int(getattr(self, "tag_window_turns", 4))
        if getattr(self, "ftt_enabled", False):
            row["verbatim_until"] = int(turn) + int(getattr(self, "ftt_ttl_turns", 12))
        # Event fields are part of the HMAC preimage for new rows.  Set them
        # before computing the integrity values.
        if event_id:
            row["event_id"] = str(event_id)
        if entry_type:
            row["entry_type"] = str(entry_type)
        if occurred_at:
            row["occurred_at"] = str(occurred_at)
        if source_message_id:
            row["source_message_id"] = str(source_message_id)
        if tier:
            row["tier"] = str(tier)
        if expires_at:
            row["expires_at"] = str(expires_at)
        if source_kind:
            value = str(source_kind)
            row["source_kind"] = value if value in {"user", "inferred", "summary", "imported"} else "unknown"
        if confidence is not None:
            row["confidence"] = round(max(0.0, min(1.0, float(confidence))), 4)
        if validated is not None:
            row["validated"] = bool(validated)
        if autobio_level:
            value = str(autobio_level)
            row["autobio_level"] = value if value in {"working", "lifetime", "general", "specific"} else "unknown"
        anchor_values = extract_anchors(text) + list(anchors or [])
        anchor_hashes = hash_anchors(anchor_values)
        if anchor_hashes:
            row["anchor_hashes"] = anchor_hashes
        if safety_guard:
            row["safety_guard"] = True
        row["text_hash"] = _text_hash(text)
        row["payload_mac"] = _payload_mac(
            str(row["memory_id"]), int(turn), stamp, row["text_hash"],
            _integrity_key(create=True),
            event_id=str(row.get("event_id") or ""),
            entry_type=str(row.get("entry_type") or ""),
            occurred_at=str(row.get("occurred_at") or ""),
            source_message_id=str(row.get("source_message_id") or ""),
            tier=str(row.get("tier") or ""),
            expires_at=str(row.get("expires_at") or ""),
            source_kind=str(row.get("source_kind") or ""),
            confidence=str(row.get("confidence") or ""),
            validated=str(row.get("validated") or ""),
            autobio_level=str(row.get("autobio_level") or ""),
                    anchor_hashes=row.get("anchor_hashes") if isinstance(row.get("anchor_hashes"), list) else None,
                    safety_guard=str(row.get("safety_guard") or ""),
        )
        if person_id:
            row["person_id"] = str(person_id)
        if context:
            row["context"] = dict(context)

        if memory_key:
            row["memory_key"] = str(memory_key)
        if admission:
            row["admission"] = admission
        if kind:
            row["kind"] = str(kind)
        if embedding:
            row["embedding"] = [float(value) for value in embedding]
            row["embedding_model"] = str(embedding_model or "")
        if isinstance(affect_tag, dict):
            row["affect_tag"] = {
                "v": round(max(-1.0, min(1.0, float(affect_tag.get("v", 0.0)))), 6),
                "a": round(max(-1.0, min(1.0, float(affect_tag.get("a", 0.0)))), 6),
            }
        with self._lock:
            self._ensure_loaded()
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(_encode_row(row), ensure_ascii=False) + "\n")
            rows = self._cache.setdefault(session_id, [])
            rows.append(row)
            if len(rows) > self.max_per_session:
                self._cache[session_id] = self._trim_rows(rows, self.max_per_session)
                self._flush()
            elif self._enforce_global_cap():
                self._flush()
            else:
                self._stamp = self._current_stamp()
            try:
                self._audit.append("append", row)
            except Exception:
                pass
        return row

    def record_usage(self, session_id: str, turn: int, text: str,
                     window: int = 4, threshold: float = 0.15) -> List[Dict]:
        try:
            return self._efficacy.record_usage(session_id, turn, text, window, threshold)
        except Exception:
            return []

    def efficacy_report(self) -> Dict:
        try:
            return self._efficacy.report()
        except Exception as exc:
            return {"error": f"{type(exc).__name__}: {exc}"}

    def verify_audit(self) -> Dict:
        try:
            return self._audit.verify()
        except Exception as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}",
                    "rows": 0, "checked": 0, "broken": 1, "errors": []}

    def baseline_audit(self) -> Dict:
        """Write one baseline event per existing row (deduplicated)."""
        with self._lock:
            self._ensure_loaded()
            written = 0
            for sid, rows in (self._cache or {}).items():
                for row in rows:
                    try:
                        self._audit.append("baseline", row, dedupe=True)
                        written += 1
                    except Exception:
                        pass
            return {"baseline_rows": written,
                    "total": sum(len(rows) for rows in (self._cache or {}).values())}

    def _stamp_integrity(self, session_id: str, row: Dict) -> None:
        if not row.get("memory_id"):
            row["memory_id"] = _content_address(
                session_id, int(row.get("turn", 0)), str(row.get("text", ""))
            )
        if not row.get("text_hash"):
            row["text_hash"] = _text_hash(str(row.get("text", "")))
        if not row.get("payload_mac"):
            row["payload_mac"] = _payload_mac(
                str(row["memory_id"]), int(row.get("turn", 0)), str(row.get("ts", "")),
                row["text_hash"], _integrity_key(create=True),
                event_id=str(row.get("event_id") or ""),
                entry_type=str(row.get("entry_type") or ""),
                occurred_at=str(row.get("occurred_at") or ""),
                source_message_id=str(row.get("source_message_id") or ""),
                tier=str(row.get("tier") or ""),
                expires_at=str(row.get("expires_at") or ""),
                source_kind=str(row.get("source_kind") or ""),
                confidence=str(row.get("confidence") or ""),
                validated=str(row.get("validated") or ""),
                autobio_level=str(row.get("autobio_level") or ""),
                    anchor_hashes=row.get("anchor_hashes") if isinstance(row.get("anchor_hashes"), list) else None,
                    safety_guard=str(row.get("safety_guard") or ""),
            )

    def backfill_integrity(self, session_id: Optional[str] = None) -> Dict:
        """Add E-03 fields to legacy rows without changing existing IDs."""
        with self._lock:
            self._ensure_loaded()
            key = _integrity_key(create=True)
            filled = 0
            id_filled = 0
            for sid, rows in (self._cache or {}).items():
                if session_id is not None and sid != session_id:
                    continue
                for row in rows:
                    if not row.get("memory_id"):
                        row["memory_id"] = _content_address(
                            sid, int(row.get("turn", 0)), str(row.get("text", ""))
                        )
                        row["legacy_id_filled"] = True
                        id_filled += 1
                    if row.get("text_hash") and row.get("payload_mac"):
                        continue
                    text = str(row.get("text", ""))
                    ts = str(row.get("ts", ""))
                    row["text_hash"] = _text_hash(text)
                    row["payload_mac"] = _payload_mac(
                        str(row["memory_id"]), int(row.get("turn", 0)), ts,
                        row["text_hash"], key,
                        event_id=str(row.get("event_id") or ""),
                        entry_type=str(row.get("entry_type") or ""),
                        occurred_at=str(row.get("occurred_at") or ""),
                        source_message_id=str(row.get("source_message_id") or ""),
                        tier=str(row.get("tier") or ""),
                        expires_at=str(row.get("expires_at") or ""),
                        source_kind=str(row.get("source_kind") or ""),
                        confidence=str(row.get("confidence") or ""),
                        validated=str(row.get("validated") or ""),
                        autobio_level=str(row.get("autobio_level") or ""),
                    anchor_hashes=row.get("anchor_hashes") if isinstance(row.get("anchor_hashes"), list) else None,
                    safety_guard=str(row.get("safety_guard") or ""),
                    )
                    row["legacy"] = True
                    filled += 1
            if filled or id_filled:
                self._flush()
            return {"filled": filled, "id_filled": id_filled,
                    "total": sum(len(rows) for rows in (self._cache or {}).values())}

    def verify(self, session_id: Optional[str] = None) -> Dict:
        """Verify content hashes and HMACs without modifying or raising.

        Rows created before E-03 have no integrity fields; they are reported as
        legacy instead of being treated as tampered. This method is fail-open.
        """
        try:
            self._ensure_loaded()
        except Exception as exc:  # decryption/key failure: report, don't crash
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}",
                    "total": 0, "checked": 0, "legacy": 0,
                    "content_changed": 0, "mac_invalid": 0, "errors": []}
        key = _integrity_key(create=False)
        key_available = bool(key)
        total = 0
        checked = 0
        legacy = 0
        content_changed = 0
        mac_invalid = 0
        errors = []
        for sid, rows in (self._cache or {}).items():
            if session_id is not None and sid != session_id:
                continue
            for row in rows:
                total += 1
                if not row.get("text_hash") or not row.get("payload_mac"):
                    legacy += 1
                    continue
                checked += 1
                text = str(row.get("text", ""))
                mid = str(row.get("memory_id", ""))
                turn = int(row.get("turn", 0))
                ts = str(row.get("ts", ""))
                digest = _text_hash(text)
                if not hmac.compare_digest(str(row.get("text_hash", "")), digest):
                    content_changed += 1
                    errors.append({"memory_id": mid, "kind": "content_changed"})
                expected = _payload_mac(
                    mid, turn, ts, str(row.get("text_hash", "")), key,
                    event_id=str(row.get("event_id") or ""),
                    entry_type=str(row.get("entry_type") or ""),
                    occurred_at=str(row.get("occurred_at") or ""),
                    source_message_id=str(row.get("source_message_id") or ""),
                    tier=str(row.get("tier") or ""),
                    expires_at=str(row.get("expires_at") or ""),
                    source_kind=str(row.get("source_kind") or ""),
                    confidence=str(row.get("confidence") or ""),
                    validated=str(row.get("validated") or ""),
                    autobio_level=str(row.get("autobio_level") or ""),
                    anchor_hashes=row.get("anchor_hashes") if isinstance(row.get("anchor_hashes"), list) else None,
                    safety_guard=str(row.get("safety_guard") or ""),
                )
                if not hmac.compare_digest(str(row.get("payload_mac", "")), expected):
                    mac_invalid += 1
                    errors.append({"memory_id": mid, "kind": "mac_invalid"})
        return {
            "ok": content_changed == 0 and mac_invalid == 0,
            "key_available": key_available,
            "total": total,
            "checked": checked,
            "legacy": legacy,
            "content_changed": content_changed,
            "mac_invalid": mac_invalid,
            "errors": errors[:50],
        }

    def delete(self, session_id: str, memory_key: Optional[str] = None,
               memory_id: Optional[str] = None, text: Optional[str] = None) -> Optional[Dict]:
        with self._lock:
            self._ensure_loaded()
            rows = self._cache.get(session_id, [])
            target = None
            for row in reversed(rows):
                if not _active(row):
                    continue
                if memory_id and row.get("memory_id") == memory_id:
                    target = row
                    break
                if memory_key and row.get("memory_key") == memory_key:
                    target = row
                    break
                if text and row.get("text") == text:
                    target = row
                    break
            if target is None:
                return None
            target["status"] = "deleted"
            target["deleted_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self._flush()
            try:
                self._audit.append("delete", target, extra={"reason": "delete"})
            except Exception:
                pass
            return target

    def correct(self, session_id: str, memory_key: str, text: str, turn: int,
                behavior: str = "deliberate",
                admission: Optional[Dict] = None) -> Optional[Dict]:
        with self._lock:
            self._ensure_loaded()
            rows = self._cache.get(session_id, [])
            target = next(
                (row for row in reversed(rows)
                 if _active(row) and row.get("memory_key") == memory_key),
                None,
            )
            if target is None:
                return None
            target["status"] = "superseded"
            target["superseded_by"] = int(turn)
            self._flush()
        record = dict(admission or {})
        record["source"] = "correction"
        record["corrected_from"] = target.get("memory_id")
        return self.add(
            session_id, turn, text, behavior,
            memory_key=memory_key,
            admission=record,
        )

    def find_by_key(self, session_id: str, memory_key: str) -> Optional[Dict]:
        if not memory_key:
            return None
        with self._lock:
            self._ensure_loaded()
            rows = self._cache.get(session_id, [])
            return next(
                (row for row in reversed(rows)
                 if _active(row) and row.get("memory_key") == memory_key),
                None,
            )

    def find_duplicate(self, session_id: str, text: str, threshold: float = 0.85,
                       window: int = 5) -> Optional[Dict]:
        q = set(_tokens(text))
        if not q:
            return None
        with self._lock:
            self._ensure_loaded()
            rows = list(self._cache.get(session_id, []))[-max(1, int(window)):]
        best = None
        best_score = 0.0
        for row in rows:
            if not _active(row) or is_synthetic_prompt(row.get("text", "")):
                continue
            t = set(_tokens(row.get("text", "")))
            union = len(q | t) or 1
            score = len(q & t) / union
            if score > best_score:
                best, best_score = row, score
        return best if best is not None and best_score >= float(threshold) else None

    def reconsolidate(
        self,
        session_id: str,
        recalled: List[Dict],
        target: Dict[str, float],
        rate: float = 0.05,
        current_turn: Optional[int] = None,
        window_turns: int = 4,
    ) -> List[Dict]:
        """Mark a labile window; a second recall inside it drifts affect_tag.

        The first recall only marks ``labile_until``. A later recall within the
        window performs the small drift. With ``current_turn=None`` the legacy
        immediate behavior is kept for callers that do not have a turn clock.
        """
        if rate <= 0 or not recalled:
            return []
        updated = []
        window = max(1, int(window_turns))
        with self._lock:
            self._ensure_loaded()
            rows = {row.get("memory_id"): row for row in self._cache.get(session_id, [])}
            for item in recalled:
                row = rows.get(item.get("memory_id"))
                tag = row.get("affect_tag") if row else None
                if not isinstance(tag, dict):
                    continue
                if current_turn is not None:
                    labile_until = int(row.get("labile_until", -1))
                    row["labile_until"] = int(current_turn) + window
                    if labile_until < int(current_turn):
                        continue
                old_v = float(tag.get("v", 0.0))
                old_a = float(tag.get("a", 0.0))
                new_v = max(-1.0, min(1.0, old_v + rate * (float(target.get("v", 0.0)) - old_v)))
                new_a = max(-1.0, min(1.0, old_a + rate * (float(target.get("a", 0.0)) - old_a)))
                row["affect_tag"] = {"v": round(new_v, 6), "a": round(new_a, 6)}
                updated.append({
                    "memory_id": row.get("memory_id"),
                    "before": {"v": old_v, "a": old_a},
                    "after": dict(row["affect_tag"]),
                    "labile_until": row.get("labile_until"),
                })
            self._flush()
        return updated

    def reinforce(self, session_id: str, row: Dict, turn: int,
                  max_accesses: int = 20) -> None:
        with self._lock:
            self._ensure_loaded()
            turns = row.setdefault("access_turns", [])
            turns.append(int(turn))
            if len(turns) > max_accesses:
                row["access_turns"] = turns[-max_accesses:]
            self._flush()

    def recent_stats(self, session_id: str, text: str, window: int = 5) -> tuple[float, int]:
        q = set(_tokens(text))
        if not q:
            return 0.0, 0
        with self._lock:
            self._ensure_loaded()
            rows = list(self._cache.get(session_id, []))[-max(1, int(window)):]
        best = 0.0
        repeats = 0
        for row in rows:
            if not _active(row) or is_synthetic_prompt(row.get("text", "")):
                continue
            t = set(_tokens(row.get("text", "")))
            if not t:
                continue
            score = len(q & t) / (len(q | t) or 1)
            best = max(best, score)
            if score > 0:
                repeats += 1
        return round(best, 4), repeats

    def search(self, session_id: str, query: str, k: int = 20) -> List[Dict]:
        """FTS5 candidate search over active memories.

        The index is in-memory and contains term hashes only.  It does not
        replace ACT-R recall; it is an explicit search API for larger memory
        sets and tooling.
        """
        if not session_id or not query:
            return []
        with self._lock:
            self._ensure_loaded()
            signature = (self._stamp, sum(len(rows) for rows in (self._cache or {}).values()))
            if self._fts_index is None or self._fts_signature != signature:
                index = MemorySearchIndex()
                active = [
                    row for rows in (self._cache or {}).values()
                    for row in rows if str(row.get("status", "active")) == "active"
                ]
                index.build(active)
                self._fts_index = index
                self._fts_signature = signature
            ids = self._fts_index.search(session_id, query, k)
            by_id = {
                str(row.get("memory_id")): row
                for row in self._cache.get(session_id, [])
                if str(row.get("status", "active")) == "active"
            }
            return [dict(by_id[memory_id]) for memory_id in ids if memory_id in by_id]

    def recall(self, session_id: str, query: str, k: int = 3,
               current_turn: Optional[int] = None,
               person_id: Optional[str] = None,
               context: Optional[Dict] = None) -> List[Dict]:
        if not query:
            return []
        with self._lock:
            self._ensure_loaded()
            rows = self._ftt_view(list(self._cache.get(session_id, [])), current_turn)
        if not rows:
            return []
        q = set(_tokens(query))
        scored = []
        for row in rows:
            if not _active(row) or is_synthetic_prompt(row.get("text", "")):
                continue
            if person_id and row.get("person_id") and str(row.get("person_id")) != str(person_id):
                continue
            t = set(_tokens(row.get("text", "")))
            overlap = len(q & t)
            union = len(q | t) or 1
            relevance = overlap / union
            anchor_match = anchor_hits(query, row_anchor_hashes(row))
            if anchor_match:
                relevance = max(relevance, min(0.95, 0.55 + 0.10 * anchor_match))
            if relevance <= 0:
                continue
            importance = float(row.get("importance", memory_importance(row.get("text", "")))) / 10.0
            importance = max(0.0, min(1.0, importance))
            if current_turn is None:
                recency = 1.0
            else:
                gap = max(0, int(current_turn) - int(row.get("turn", 0)))
                recency = RECENCY_DECAY ** gap
            score = (
                RECALL_WEIGHTS["relevance"] * relevance
                + RECALL_WEIGHTS["importance"] * importance
                + RECALL_WEIGHTS["recency"] * recency
            )
            if anchor_match:
                score += 0.15
            if getattr(self, "context_enabled", False):
                score += context_module.boost(context, row.get("context"),
                                               getattr(self, "context_weight", 0.2))
            if (getattr(self, "rif_enabled", False) and current_turn is not None
                    and int(row.get("rif_until", -1) or -1) >= int(current_turn)):
                score -= float(getattr(self, "rif_penalty", 0.3))
            scored.append((score, row.get("turn", 0), row))
        scored.sort(
            key=lambda item: (bool(item[2].get("safety_guard")), item[0], item[1]),
            reverse=True,
        )
        result = [row for _, _, row in scored[:k]]
        for row, (_score, _turn, _row) in zip(result, scored[:k]):
            row["anchor_hits"] = anchor_hits(query, row_anchor_hashes(row))
        self._mark_rif(session_id, result, current_turn)
        try:
            self._efficacy.record_recall(session_id, current_turn or 0, query, result)
        except Exception:
            pass
        return result

    def recall_activated(self, session_id: str, query: str, current_turn: int,
                         k: int = 3, activation_cfg: Optional[Dict] = None,
                         rng: Optional[random.Random] = None,
                         now: Optional[float] = None,
                         mood_dev: Optional[List[float]] = None,
                         embedding_cfg: Optional[Dict] = None,
                         person_id: Optional[str] = None,
                         context: Optional[Dict] = None) -> List[Dict]:
        result = activated.recall(
            self, session_id, query, current_turn, k, activation_cfg,
            rng, now, mood_dev, embedding_cfg, person_id=person_id,
            context=context,
        )
        try:
            self._efficacy.record_recall(session_id, current_turn, query, result)
        except Exception:
            pass
        return result

    def recall_tiered(self, session_id: str, query: str, current_turn: int,
                      k: int = 3, activation_cfg: Optional[Dict] = None,
                      rng: Optional[random.Random] = None,
                      now: Optional[float] = None,
                      mood_dev: Optional[List[float]] = None,
                      embedding_cfg: Optional[Dict] = None,
                      person_id: Optional[str] = None,
                      context: Optional[Dict] = None) -> List[Dict]:
        """Recall with a per-tier quota while preserving activation order."""
        cfg = dict(activation_cfg or {})
        tiers = dict(cfg.get("tiers") or {})
        quota = {str(key): max(0, int(value)) for key, value in (tiers.get("quota") or {}).items()}
        if not tiers.get("enabled", False) or not quota:
            return self.recall_activated(
                session_id, query, current_turn, k=k, activation_cfg=cfg,
                rng=rng, now=now, mood_dev=mood_dev, embedding_cfg=embedding_cfg,
                person_id=person_id, context=context,
            )
        quota_total = sum(quota.values())
        if quota_total <= 0:
            return self.recall_activated(
                session_id, query, current_turn, k=k, activation_cfg=cfg,
                rng=rng, now=now, mood_dev=mood_dev, embedding_cfg=embedding_cfg,
                person_id=person_id, context=context,
            )
        candidate_pool = max(12, int(k) * 3, quota_total * 3)
        candidates = activated.recall(
            self, session_id, query, current_turn, candidate_pool,
            cfg, rng, now, mood_dev, embedding_cfg, person_id=person_id,
            context=context,
        )
        selected: List[Dict] = []
        used = {key: 0 for key in quota}
        for row in candidates:
            tier = str(row.get("tier") or "legacy")
            limit = quota.get(tier, quota.get("legacy", 0))
            if used.get(tier, 0) >= limit:
                continue
            used[tier] = used.get(tier, 0) + 1
            selected.append(row)
            if len(selected) >= max(1, int(k)):
                break
        if len(selected) < max(1, int(k)):
            chosen = {id(row) for row in selected}
            for row in candidates:
                if id(row) in chosen:
                    continue
                selected.append(row)
                if len(selected) >= max(1, int(k)):
                    break
        try:
            self._efficacy.record_recall(session_id, current_turn, query, selected)
        except Exception:
            pass
        return selected

    def candidates(self, session_id: Optional[str] = None,
                   limit: int = 100) -> List[Dict]:
        """List candidate memories without promoting them."""
        with self._lock:
            self._ensure_loaded()
            rows = []
            for sid, items in (self._cache or {}).items():
                if session_id is not None and sid != session_id:
                    continue
                for row in items:
                    if str(row.get("status", "active")) == "candidate":
                        rows.append(row)
            rows.sort(key=lambda row: (int(row.get("turn", 0)), str(row.get("created_at", ""))), reverse=True)
            return rows[:max(1, int(limit))]

    def candidate_conflicts(self, session_id: Optional[str] = None,
                            limit: int = 100, threshold: float = 0.25) -> List[Dict]:
        """Return candidates with possible duplicate/conflict active memories.

        This is a deterministic lexical pre-screen, not an NLI verdict.  It is
        intentionally conservative: callers should review, never auto-merge.
        """
        cues = ("不是", "没有", "不再", "不喜欢", "改成", "改为", "其实",
                "但是", "却", "错了", "别", "取消")
        with self._lock:
            self._ensure_loaded()
            candidates = []
            for sid, rows in (self._cache or {}).items():
                if session_id is not None and sid != session_id:
                    continue
                active = [
                    row for row in rows
                    if str(row.get("status", "active")) == "active"
                ]
                for row in rows:
                    if str(row.get("status", "active")) != "candidate":
                        continue
                    cand_tokens = set(_tokens(str(row.get("text", ""))))
                    conflicts = []
                    for other in active:
                        if not cand_tokens:
                            break
                        other_tokens = set(_tokens(str(other.get("text", ""))))
                        union = len(cand_tokens | other_tokens) or 1
                        overlap = len(cand_tokens & other_tokens) / union
                        if overlap < float(threshold):
                            continue
                        cand_text = str(row.get("text", ""))
                        other_text = str(other.get("text", ""))
                        kind = "possible_duplicate"
                        if any(cue in cand_text or cue in other_text for cue in cues):
                            kind = "possible_conflict"
                        conflicts.append({
                            "memory_id": other.get("memory_id"),
                            "turn": other.get("turn"),
                            "overlap": round(overlap, 4),
                            "kind": kind,
                            "other_text": str(other.get("text", ""))[:120],
                        })
                    conflicts.sort(key=lambda item: float(item["overlap"]), reverse=True)
                    candidates.append({
                        **dict(row),
                        "conflicts": conflicts[:5],
                        "peer_conflicts": [],
                    })
            # Compare pending candidates with each other too.  This keeps the
            # inbox from presenting two contradictory proposals as independent.
            for index, row in enumerate(candidates):
                tokens = set(_tokens(str(row.get("text", ""))))
                peers = []
                for other in candidates[index + 1:]:
                    if str(other.get("session_id")) != str(row.get("session_id")):
                        continue
                    other_tokens = set(_tokens(str(other.get("text", ""))))
                    union = len(tokens | other_tokens) or 1
                    overlap = len(tokens & other_tokens) / union
                    if overlap < float(threshold):
                        continue
                    kind = "possible_duplicate"
                    if any(cue in str(row.get("text", "")) or cue in str(other.get("text", "")) for cue in cues):
                        kind = "possible_conflict"
                    edge = {
                        "memory_id": other.get("memory_id"),
                        "turn": other.get("turn"),
                        "overlap": round(overlap, 4),
                        "kind": kind,
                        "other_text": str(other.get("text", ""))[:120],
                    }
                    peers.append(edge)
                    other.setdefault("peer_conflicts", []).append({
                        "memory_id": row.get("memory_id"),
                        "turn": row.get("turn"),
                        "overlap": round(overlap, 4),
                        "kind": kind,
                        "other_text": str(row.get("text", ""))[:120],
                    })
                row["peer_conflicts"] = sorted(peers, key=lambda item: float(item["overlap"]), reverse=True)[:5]
            candidates.sort(key=lambda row: (int(row.get("turn", 0)), str(row.get("created_at", ""))), reverse=True)
            return candidates[:max(1, int(limit))]

    def update_candidate(self, session_id: str, memory_id: str, text: str,
                         behavior: Optional[str] = None,
                         importance: Optional[float] = None,
                         safety_guard: Optional[bool] = None) -> Optional[Dict]:
        """Edit a pending candidate without promoting it."""
        text = redact_text(str(text or "").strip())
        if not text:
            return None
        key = _integrity_key(create=True)
        with self._lock:
            self._ensure_loaded()
            for row in self._cache.get(session_id, []):
                if str(row.get("memory_id")) != str(memory_id):
                    continue
                if str(row.get("status", "active")) != "candidate":
                    return None
                row["text"] = text
                row["text_hash"] = _text_hash(text)
                anchor_hashes = hash_anchors(extract_anchors(text))
                if anchor_hashes:
                    row["anchor_hashes"] = anchor_hashes
                else:
                    row.pop("anchor_hashes", None)
                if behavior:
                    row["behavior"] = str(behavior)
                if importance is not None:
                    row["importance"] = round(max(0.0, min(10.0, float(importance))), 2)
                if safety_guard is not None:
                    if safety_guard:
                        row["safety_guard"] = True
                    else:
                        row.pop("safety_guard", None)
                self._resign_row(row, key)
                self._flush()
                try:
                    self._audit.append("edit_candidate", row)
                except Exception:
                    pass
                return row
        return None

    def promote_candidate(self, session_id: str, memory_id: str) -> Optional[Dict]:
        key = _integrity_key(create=True)
        with self._lock:
            self._ensure_loaded()
            for row in self._cache.get(session_id, []):
                if str(row.get("memory_id")) != str(memory_id):
                    continue
                if str(row.get("status", "active")) != "candidate":
                    return None
                row["status"] = "active"
                row["promoted_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                row["promoted_from"] = "candidate"
                # A consolidated candidate owns the source rows until
                # promotion; move them to the normal consolidated marker.
                for source in self._cache.get(session_id, []):
                    if str(source.get("candidate_into")) == str(row.get("turn")):
                        source.pop("candidate_into", None)
                        source["consolidated_into"] = row.get("turn")
                        self._resign_row(source, key)
                self._resign_row(row, key)
                self._flush()
                try:
                    self._audit.append("promote_candidate", row)
                except Exception:
                    pass
                return row
        return None

    def dismiss_candidate(self, session_id: str, memory_id: str,
                          reason: str = "") -> Optional[Dict]:
        key = _integrity_key(create=True)
        with self._lock:
            self._ensure_loaded()
            for row in self._cache.get(session_id, []):
                if str(row.get("memory_id")) != str(memory_id):
                    continue
                if str(row.get("status", "active")) != "candidate":
                    return None
                row["status"] = "dismissed"
                row["dismissed_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                if reason:
                    row["dismiss_reason"] = str(reason)[:200]
                # Dismissal releases the source rows back to normal recall.
                for source in self._cache.get(session_id, []):
                    if str(source.get("candidate_into")) == str(row.get("turn")):
                        source.pop("candidate_into", None)
                        self._resign_row(source, key)
                self._resign_row(row, key)
                self._flush()
                try:
                    self._audit.append("dismiss_candidate", row)
                except Exception:
                    pass
                return row
        return None

    def set_safety_guard(self, session_id: str,
                         memory_id: Optional[str] = None,
                         memory_key: Optional[str] = None,
                         guard: bool = True) -> Optional[Dict]:
        """Mark or clear an existing memory as a safety constraint.

        Safety flags are persisted and re-signed so they participate in the
        integrity check.  Callers decide which memories are safety-critical;
        this method does not infer that from content.
        """
        key = _integrity_key(create=True)
        with self._lock:
            self._ensure_loaded()
            rows = self._cache.get(session_id, [])
            for row in rows:
                if memory_id and str(row.get("memory_id")) == str(memory_id):
                    break
                if memory_key and str(row.get("memory_key")) == str(memory_key):
                    break
            else:
                return None
            if guard:
                row["safety_guard"] = True
            else:
                row.pop("safety_guard", None)
            self._resign_row(row, key)
            self._flush()
            try:
                self._audit.append("safety_flag", row)
            except Exception:
                pass
            return row

    def backfill_anchors(self, session_id: Optional[str] = None,
                         dry_run: bool = False,
                         include_inactive: bool = False) -> Dict:
        """Add anchor hashes to legacy rows and re-sign their HMACs."""
        key = _integrity_key(create=True)
        changed = 0
        scanned = 0
        with self._lock:
            self._ensure_loaded()
            for sid, rows in (self._cache or {}).items():
                if session_id is not None and sid != session_id:
                    continue
                for row in rows:
                    if not include_inactive and str(row.get("status", "active")) != "active":
                        continue
                    scanned += 1
                    if row.get("anchor_hashes"):
                        continue
                    anchors = hash_anchors(extract_anchors(str(row.get("text", ""))))
                    if not anchors:
                        continue
                    changed += 1
                    if dry_run:
                        continue
                    row["anchor_hashes"] = anchors
                    self._resign_row(row, key)
                    try:
                        self._audit.append("backfill_anchors", row)
                    except Exception:
                        pass
            if changed and not dry_run:
                self._flush()
            return {
                "scanned": scanned,
                "changed": changed,
                "dry_run": bool(dry_run),
                "include_inactive": bool(include_inactive),
                "session_id": session_id,
            }

    def resolve_conflicts(self, session_id: str, cfg: Optional[Dict] = None,
                           new_ids: Optional[List[str]] = None) -> Dict:
        """Mark older memories superseded by explicit newer corrections.

        This is deliberately rule-based and opt-in.  It only reacts to a
        correction cue (改成/搬到/最终/...) plus lexical overlap, so ordinary
        nearby memories are not silently deleted.
        """
        conflict_cfg = dict(cfg or {})
        if not conflict_cfg.get("enabled", False):
            return {"enabled": False, "superseded": 0, "ids": []}
        cues = tuple(conflict_cfg.get("cues") or (
            "改成", "搬到", "改为", "改到", "最终", "现在住", "已经搬", "换成", "变成",
        ))
        min_overlap = float(conflict_cfg.get("min_overlap", 0.25))
        wanted = {str(value) for value in (new_ids or [])}
        superseded: List[str] = []
        key = _integrity_key(create=True)
        with self._lock:
            self._ensure_loaded()
            rows = self._cache.get(session_id, [])
            ordered = sorted(rows, key=lambda row: (int(row.get("turn", 0)), str(row.get("created_at", ""))))
            for index, new in enumerate(ordered):
                if str(new.get("status", "active")) != "active":
                    continue
                if wanted and str(new.get("memory_id")) not in wanted:
                    continue
                if str(new.get("entry_type") or "factual") == "relational":
                    continue
                new_text = str(new.get("text", ""))
                if not any(cue in new_text for cue in cues):
                    continue
                new_tokens = set(_tokens(new_text))
                for old in ordered[:index]:
                    if str(old.get("status", "active")) != "active":
                        continue
                    if str(old.get("tier") or "") not in ("stm", "ltm"):
                        continue
                    old_tokens = set(_tokens(str(old.get("text", ""))))
                    old_text = str(old.get("text", ""))
                    union = len(new_tokens | old_tokens) or 1
                    overlap = len(new_tokens & old_tokens) / union
                    # Residence corrections often share only the subject:
                    # "以前住在北京" vs "已经搬到上海".  Treat the shared
                    # residence predicate as the topic link.
                    residence_topic = (
                        ("搬到" in new_text or "住" in new_text)
                        and ("住" in old_text or "搬到" in old_text)
                    )
                    if overlap < min_overlap and not residence_topic:
                        continue
                    old["status"] = "superseded"
                    old["superseded_by"] = str(new.get("memory_id", ""))
                    old["superseded_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    old["archive_reason"] = "newer_correction"
                    self._resign_row(old, key)
                    superseded.append(str(old.get("memory_id", "")))
            if superseded:
                self._flush()
        return {"enabled": True, "superseded": len(superseded), "ids": superseded}

    def max_turn(self, session_id: str) -> int:
        with self._lock:
            self._ensure_loaded()
            rows = self._cache.get(session_id, [])
            return max((int(row.get("turn", 0)) for row in rows), default=0)

    def session_ids(self) -> List[str]:
        with self._lock:
            self._ensure_loaded()
            return sorted(self._cache)

    def plan_consolidation(self, session_id: str, current_turn: int,
                           cfg: Optional[Dict] = None) -> List[Dict]:
        with self._lock:
            self._ensure_loaded()
            rows = list(self._cache.get(session_id, []))
        return consolidation.plan(rows, cfg)

    def consolidate(self, session_id: str, current_turn: int,
                    cfg: Optional[Dict] = None, summarizer=None) -> Dict:
        with self._lock:
            self._ensure_loaded()
            rows = self._cache.setdefault(session_id, [])
            result = consolidation.apply(rows, session_id, current_turn, cfg, summarizer)
            if result["created"]:
                targets = []
                for group in result.get("groups") or []:
                    new_turn = int(group.get("turn", -1))
                    target = next(
                        (row for row in reversed(rows) if int(row.get("turn", -1)) == new_turn),
                        None,
                    )
                    if target is not None:
                        self._stamp_integrity(session_id, target)
                        targets.append((target, group))
                self._flush()
                for target, group in targets:
                    try:
                        self._audit.append("consolidate", target,
                                           extra={"sources": group.get("sources") or []})
                    except Exception:
                        pass
            return result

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
