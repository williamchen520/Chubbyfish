"""HTTP supervisor for out-of-process perception plugins.

Plugins stay separate processes.  The supervisor only:
* checks /health
* forwards observations to a configured endpoint
* times out
* trips a circuit breaker
* writes versioned audit records
"""

from __future__ import annotations

import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .plugin_api import ObservationError, validate_observation
from .plugin_registry import PluginRegistry


@dataclass
class CircuitBreaker:
    failure_threshold: int = 3
    cooldown_seconds: float = 30.0
    failures: int = 0
    opened_at: Optional[float] = None
    state: str = "closed"

    def allow(self, now: Optional[float] = None) -> bool:
        now = time.monotonic() if now is None else now
        if self.state == "closed":
            return True
        if self.state == "open":
            if self.opened_at is not None and now - self.opened_at >= self.cooldown_seconds:
                self.state = "half-open"
                return True
            return False
        return True  # half-open: one trial

    def success(self) -> None:
        self.failures = 0
        self.opened_at = None
        self.state = "closed"

    def failure(self, now: Optional[float] = None) -> None:
        now = time.monotonic() if now is None else now
        self.failures += 1
        if self.failures >= self.failure_threshold:
            self.state = "open"
            self.opened_at = now

    def status(self) -> Dict[str, Any]:
        return {"state": self.state, "failures": self.failures,
                "failure_threshold": self.failure_threshold,
                "cooldown_seconds": self.cooldown_seconds}


@dataclass
class PluginEndpoint:
    plugin_id: str
    base_url: str
    health_path: str = "/health"
    observe_path: str = "/v1/observations"
    timeout_s: float = 3.0
    permissions: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "PluginEndpoint":
        plugin_id = str(raw.get("plugin_id") or "").strip()
        if not plugin_id:
            raise ValueError("plugin_id is required")
        base = str(raw.get("base_url") or "").rstrip("/")
        parsed = urllib.parse.urlparse(base)
        if parsed.scheme not in ("http", "https") or parsed.hostname not in (
            "127.0.0.1", "localhost", "::1"
        ):
            raise ValueError("plugin endpoint must be local http(s)")
        return cls(
            plugin_id=plugin_id,
            base_url=base,
            health_path=str(raw.get("health_path") or "/health"),
            observe_path=str(raw.get("observe_path") or "/v1/observations"),
            timeout_s=max(0.1, min(30.0, float(raw.get("timeout_s", 3.0)))),
            permissions=[str(x) for x in (raw.get("permissions") or [])],
        )


class PluginSupervisor:
    def __init__(self, endpoints: Optional[Dict[str, PluginEndpoint]] = None,
                 registry: Optional[PluginRegistry] = None,
                 audit_path: Optional[str | Path] = None):
        self.endpoints = dict(endpoints or {})
        self.registry = registry or PluginRegistry()
        self.breakers = {pid: CircuitBreaker() for pid in self.endpoints}
        self.audit_path = Path(audit_path) if audit_path else None
        if self.audit_path:
            self.audit_path.parent.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_file(cls, path: str | Path, registry: Optional[PluginRegistry] = None,
                  audit_path: Optional[str | Path] = None) -> "PluginSupervisor":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        endpoints = {}
        for row in raw.get("plugins") or []:
            endpoint = PluginEndpoint.from_dict(row)
            endpoints[endpoint.plugin_id] = endpoint
        return cls(endpoints=endpoints, registry=registry, audit_path=audit_path)

    def _audit(self, plugin_id: str, action: str, outcome: str,
               latency_ms: float, error: str = "") -> None:
        if not self.audit_path:
            return
        version = ""
        manifest = self.registry.get(plugin_id)
        if manifest:
            version = manifest.get("version", "")
        row = {
            "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "plugin_id": plugin_id,
            "plugin_version": version,
            "action": action,
            "outcome": outcome,
            "latency_ms": round(latency_ms, 1),
            "error": error[:300],
        }
        with self.audit_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    def _request(self, endpoint: PluginEndpoint, path: str, payload: Optional[Dict[str, Any]] = None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            endpoint.base_url + path,
            data=data,
            headers={"content-type": "application/json"},
            method="POST" if data is not None else "GET",
        )
        with urllib.request.urlopen(request, timeout=endpoint.timeout_s) as response:
            body = response.read().decode("utf-8")
            return response.status, json.loads(body) if body else {}

    def health(self, plugin_id: str) -> Dict[str, Any]:
        endpoint = self.endpoints.get(plugin_id)
        if endpoint is None:
            return {"ok": False, "plugin_id": plugin_id, "error": "no endpoint"}
        breaker = self.breakers.setdefault(plugin_id, CircuitBreaker())
        if not breaker.allow():
            return {"ok": False, "plugin_id": plugin_id, "error": "circuit_open",
                    "circuit": breaker.status()}
        started = time.perf_counter()
        try:
            status, body = self._request(endpoint, endpoint.health_path)
            breaker.success()
            latency = (time.perf_counter() - started) * 1000
            self._audit(plugin_id, "health", "ok", latency)
            return {"ok": True, "plugin_id": plugin_id, "status": status,
                    "body": body, "circuit": breaker.status()}
        except Exception as exc:
            breaker.failure()
            latency = (time.perf_counter() - started) * 1000
            self._audit(plugin_id, "health", "error", latency, str(exc))
            return {"ok": False, "plugin_id": plugin_id, "error": str(exc)[:300],
                    "circuit": breaker.status()}

    def forward(self, plugin_id: str, session_id: str,
                observation: Dict[str, Any]) -> Dict[str, Any]:
        if not session_id:
            raise ValueError("session_id is required")
        row = validate_observation(observation)
        endpoint = self.endpoints.get(plugin_id)
        if endpoint is None:
            return {"ok": False, "plugin_id": plugin_id, "error": "no endpoint"}
        breaker = self.breakers.setdefault(plugin_id, CircuitBreaker())
        if not breaker.allow():
            self._audit(plugin_id, "forward", "circuit_open", 0.0)
            return {"ok": False, "plugin_id": plugin_id, "error": "circuit_open",
                    "circuit": breaker.status()}
        started = time.perf_counter()
        try:
            status, body = self._request(
                endpoint, endpoint.observe_path,
                {"session_id": session_id, "observation": row},
            )
            breaker.success()
            latency = (time.perf_counter() - started) * 1000
            self._audit(plugin_id, "forward", "ok", latency)
            return {"ok": True, "plugin_id": plugin_id, "status": status,
                    "body": body, "circuit": breaker.status()}
        except Exception as exc:
            breaker.failure()
            latency = (time.perf_counter() - started) * 1000
            self._audit(plugin_id, "forward", "error", latency, str(exc))
            return {"ok": False, "plugin_id": plugin_id, "error": str(exc)[:300],
                    "circuit": breaker.status()}

    def status(self) -> Dict[str, Any]:
        return {
            "plugins": [
                {"plugin_id": pid, "base_url": ep.base_url,
                 "permissions": ep.permissions,
                 "circuit": self.breakers.get(pid, CircuitBreaker()).status()}
                for pid, ep in sorted(self.endpoints.items())
            ]
        }
