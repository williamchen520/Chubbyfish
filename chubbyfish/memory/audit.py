"""Append-only memory audit ledger (E-04).

The ledger stores only hashes and identifiers, never memory text. Each line is
hash-chained to the previous one so deleting or rewriting history is visible.
"""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ZERO_HASH = "0" * 64


def _canonical(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _digest(payload: Dict[str, Any]) -> str:
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


class MemoryAuditLedger:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _rows(self) -> List[Dict[str, Any]]:
        if not self.path.exists():
            return []
        rows = []
        for line in self.path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if not isinstance(row, dict) or "seq" not in row or "entry_hash" not in row:
                    row = {"_broken": True}
                rows.append(row)
            except json.JSONDecodeError:
                rows.append({"_broken": True})
        return rows

    def append(self, kind: str, row: Dict[str, Any],
               extra: Optional[Dict[str, Any]] = None,
               dedupe: bool = False) -> Dict[str, Any]:
        with self._lock:
            rows = self._rows()
            valid = [r for r in rows if not r.get("_broken")]
            if dedupe and valid:
                key = (str(kind), str(row.get("memory_id", "")),
                       str(row.get("text_hash", "")))
                for existing in valid:
                    if (str(existing.get("kind")), str(existing.get("memory_id")),
                            str(existing.get("text_hash"))) == key:
                        return existing
            prev_hash = str(valid[-1].get("entry_hash")) if valid else ZERO_HASH
            seq = int(valid[-1].get("seq", 0)) + 1 if valid else 1
            entry: Dict[str, Any] = {
                "seq": seq,
                "ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
                "kind": str(kind),
                "memory_id": str(row.get("memory_id", "")),
                "turn": int(row.get("turn", 0)),
                "text_hash": str(row.get("text_hash", "")),
                "payload_mac": str(row.get("payload_mac", "")),
                "prev_hash": prev_hash,
            }
            if extra:
                entry.update({str(k): v for k, v in extra.items()})
            entry["entry_hash"] = _digest(entry)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
                handle.flush()
            return entry

    def verify(self) -> Dict[str, Any]:
        rows = self._rows()
        previous = ZERO_HASH
        checked = 0
        broken = 0
        errors: List[Dict[str, Any]] = []
        for index, row in enumerate(rows, start=1):
            if row.get("_broken"):
                broken += 1
                errors.append({"line": index, "kind": "invalid_json"})
                continue
            expected_seq = index
            if int(row.get("seq", 0)) != expected_seq:
                broken += 1
                errors.append({"line": index, "kind": "bad_sequence",
                               "seq": row.get("seq"), "expected": expected_seq})
            if str(row.get("prev_hash", "")) != previous:
                broken += 1
                errors.append({"line": index, "kind": "broken_prev_hash"})
            body = {k: v for k, v in row.items() if k != "entry_hash"}
            if str(row.get("entry_hash", "")) != _digest(body):
                broken += 1
                errors.append({"line": index, "kind": "bad_entry_hash"})
            previous = str(row.get("entry_hash", ""))
            checked += 1
        return {
            "ok": broken == 0,
            "path": str(self.path),
            "rows": len(rows),
            "checked": checked,
            "broken": broken,
            "errors": errors[:50],
        }
