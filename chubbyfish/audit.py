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
            self._fh = self.path.open("a", encoding="utf-8")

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
