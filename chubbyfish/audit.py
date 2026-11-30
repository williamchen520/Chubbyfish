"""Append-only JSONL audit trail.

One line per decision, containing every number needed to replay or plot the
run: inputs, traits, affect, logits, probabilities, the sampled branch, style
coefficients and alerts.  This is what makes the component auditable rather
than "vibe-checked".
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional


class AuditLogger:
    # Rotate before opening a new writer so a running sidecar cannot grow one
    # JSONL file without bound. One generation is kept: audit.jsonl.1.
    MAX_BYTES = 10 * 1024 * 1024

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
        if enabled:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._rotate_if_needed()
            self._fh = self.path.open("a", encoding="utf-8")

    def _rotate_if_needed(self) -> None:
        try:
            if not self.path.exists() or self.path.stat().st_size < self.MAX_BYTES:
                return
            rotated = self.path.with_name(self.path.name + ".1")
            os.replace(self.path, rotated)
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
    def read(path: str | Path) -> list:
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
    def tail(path: str | Path, limit: int = 50) -> list:
        """Read only the last `limit` JSONL rows, without loading the whole file."""
        p = Path(path)
        if not p.exists() or limit <= 0:
            return []
        with p.open("rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            chunk = 4096
            data = b""
            pos = size
            while pos > 0 and data.count(b"\n") <= limit:
                step = min(chunk, pos)
                pos -= step
                fh.seek(pos)
                data = fh.read(step) + data
                chunk = min(chunk * 2, 1024 * 1024)
        lines = [line for line in data.decode("utf-8", "replace").splitlines() if line.strip()]
        if pos > 0 and lines:
            lines = lines[1:]  # first line may be a partial row
        rows = []
        for line in lines[-max(1, limit):]:
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return rows
