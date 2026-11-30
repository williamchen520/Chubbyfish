"""Append-only JSONL audit trail.

One line per decision, containing every number needed to replay or plot the
run: inputs, traits, affect, logits, probabilities, the sampled branch, style
coefficients and alerts.  This is what makes the component auditable rather
than "vibe-checked".
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from .crypto import decrypt_text, encrypt_text

ZERO_HASH = "0" * 64


def _canonical(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _digest(payload: Dict[str, Any]) -> str:
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


class AuditLogger:
    # Rotate before opening a new writer so a running sidecar cannot grow one
    # JSONL file without bound. Keep three generations: audit.jsonl.1 .. .3.
    MAX_BYTES = 10 * 1024 * 1024
    KEEP_GENERATIONS = 3

    def __init__(
        self,
        path: str | Path,
        run_id: str,
        config_digest: str,
        personality_id: str,
        enabled: bool = True,
    ) -> None:
        self.path = Path(path)
        self.run_id = run_id
        self.config_digest = config_digest
        self.personality_id = personality_id
        self.enabled = enabled
        self._fh = None
        self._last_hash = ZERO_HASH
        if enabled:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._last_hash = self._read_last_hash()
            self._rotate_if_needed()
            self._fh = self.path.open("a", encoding="utf-8")

    def _read_last_hash(self) -> str:
        for candidate in (self.path, self.path.with_name(self.path.name + ".1")):
            try:
                rows = self.tail(candidate, 1)
            except OSError:
                continue
            if rows and rows[-1].get("hash"):
                return str(rows[-1]["hash"])
        return ZERO_HASH

    def _rotate_if_needed(self) -> None:
        try:
            if not self.path.exists() or self.path.stat().st_size < self.MAX_BYTES:
                return
            oldest = self.path.with_name(f"{self.path.name}.{self.KEEP_GENERATIONS}")
            if oldest.exists():
                oldest.unlink()
            for index in range(self.KEEP_GENERATIONS - 1, 0, -1):
                source = self.path.with_name(f"{self.path.name}.{index}")
                target = self.path.with_name(f"{self.path.name}.{index + 1}")
                if source.exists():
                    os.replace(source, target)
            os.replace(self.path, self.path.with_name(f"{self.path.name}.1"))
        except OSError:
            # Rotation is best-effort: a failed rename must not stop decisions.
            return

    def write(self, record: Dict[str, Any]) -> None:
        if not self._fh:
            return
        payload = {
            "run_id": self.run_id,
            "config_digest": self.config_digest,
            "personality_id": self.personality_id,
            **record,
        }
        payload["prev_hash"] = self._last_hash
        if isinstance(payload.get("context_summary"), str):
            payload["context_summary"] = encrypt_text(payload["context_summary"])
        payload["hash"] = _digest(payload)
        self._last_hash = payload["hash"]
        self._fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self._fh.flush()

    def close(self) -> None:
        if self._fh:
            self._fh.close()
            self._fh = None

    def __enter__(self) -> "AuditLogger":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    @staticmethod
    def _read_raw(path: str | Path) -> list:
        rows = []
        p = Path(path)
        if not p.exists():
            return rows
        with p.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows

    @staticmethod
    def _decode_row(row: Dict[str, Any]) -> Dict[str, Any]:
        value = row.get("context_summary")
        if isinstance(value, str):
            decoded = decrypt_text(value)
            if decoded != value:
                row = dict(row)
                row["context_summary"] = decoded
        return row

    @staticmethod
    def read(path: str | Path) -> list:
        return [AuditLogger._decode_row(row) for row in AuditLogger._read_raw(path)]

    @staticmethod
    def tail(path: str | Path, limit: int = 50) -> list:
        """Read only the last `limit` JSONL rows, without loading the whole file."""
        return AuditLogger.tail_matching(path, limit, None)

    @staticmethod
    def tail_matching(path: str | Path, limit: int = 50, predicate=None,
                      max_scan_bytes: int = 64 * 1024 * 1024) -> list:
        """Read backwards until `limit` rows match `predicate` (or the scan cap).

        `/v1/audit?run_id=` must find an old session even when thousands of
        other sessions were appended later; a fixed "last N lines" window
        silently loses it. This scans in chunks from EOF and stops as soon as
        enough matching rows are collected.
        """
        p = Path(path)
        if not p.exists() or limit <= 0:
            return []
        rows = []
        with p.open("rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            pos = size
            chunk = 64 * 1024
            buffer = b""
            scanned = 0
            while pos > 0 and len(rows) < limit and scanned < max_scan_bytes:
                step = min(chunk, pos)
                pos -= step
                scanned += step
                fh.seek(pos)
                block = fh.read(step) + buffer
                lines = block.split(b"\n")
                if pos > 0:
                    buffer = lines[0]
                    lines = lines[1:]
                else:
                    buffer = b""
                for raw in reversed(lines):
                    if not raw.strip():
                        continue
                    try:
                        row = json.loads(raw.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        continue
                    row = AuditLogger._decode_row(row)
                    if predicate is not None and not predicate(row):
                        continue
                    rows.append(row)
                    if len(rows) >= limit:
                        break
        rows.reverse()
        return rows

    @staticmethod
    def verify_chain(path: str | Path) -> Dict[str, Any]:
        """Verify the hash chain; legacy rows without `hash` are counted but skipped."""
        rows = AuditLogger._read_raw(path)
        previous: Optional[str] = None
        hashed = 0
        legacy = 0
        broken_at: Optional[int] = None
        reason = ""
        for index, row in enumerate(rows):
            if not row.get("hash"):
                legacy += 1
                continue
            body = {k: v for k, v in row.items() if k != "hash"}
            if _digest(body) != row["hash"]:
                broken_at, reason = index, "digest mismatch"
                break
            if previous is not None and row.get("prev_hash") != previous:
                broken_at, reason = index, "prev_hash mismatch"
                break
            previous = row["hash"]
            hashed += 1
        return {
            "ok": broken_at is None,
            "records": len(rows),
            "hashed": hashed,
            "legacy": legacy,
            "broken_at": broken_at,
            "reason": reason,
        }

    @staticmethod
    def prune(path: str | Path, days: int) -> int:
        """Drop audit rows older than `days`; unparsable rows are kept."""
        if days <= 0:
            return 0
        p = Path(path)
        if not p.exists():
            return 0
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        kept = []
        removed = 0
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                kept.append(line)
                continue
            stamp = row.get("timestamp")
            if not stamp:
                kept.append(line)
                continue
            try:
                when = datetime.fromisoformat(str(stamp))
            except ValueError:
                kept.append(line)
                continue
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            if when < cutoff:
                removed += 1
            else:
                kept.append(line)
        if removed:
            temporary = p.with_name(p.name + ".tmp")
            temporary.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")
            os.replace(temporary, p)
        return removed
