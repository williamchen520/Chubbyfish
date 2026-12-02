"""Fail-open client for the out-of-process observation host."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional


class ObservationClient:
    def __init__(self, host: str, token: str = "", timeout_s: float = 1.5):
        self.host = host.rstrip("/")
        self.token = token
        self.timeout_s = max(0.1, min(10.0, float(timeout_s)))
        self.last_error = ""
        self.last_count = 0

    def drain(self, session_id: str) -> List[Dict[str, Any]]:
        if not self.host:
            return []
        body = json.dumps({"session_id": session_id, "action": "drain"}).encode("utf-8")
        headers = {"content-type": "application/json"}
        if self.token:
            headers["authorization"] = "Bearer " + self.token
        request = urllib.request.Request(
            self.host + "/v1/observations",
            data=body, headers=headers, method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
                raw = response.read().decode("utf-8")
            payload = json.loads(raw) if raw else {}
            rows = list(payload.get("observations") or [])
            self.last_count = len(rows)
            self.last_error = ""
            return rows
        except (OSError, ValueError, urllib.error.URLError) as exc:
            self.last_error = str(exc)[:300]
            self.last_count = 0
            return []

    def status(self) -> Dict[str, Any]:
        return {"enabled": bool(self.host), "host": self.host,
                "last_count": self.last_count, "last_error": self.last_error}
