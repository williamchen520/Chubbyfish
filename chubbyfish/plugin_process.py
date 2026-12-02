"""Managed external plugin processes.

This is lifecycle management, not an OS sandbox.  It runs only commands from a
local config, with an allowlisted permission declaration, a fixed working
directory, and a localhost-only health URL.  Do not treat it as a security
boundary for untrusted code.
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .plugin_sandbox import WindowsJob, supported as sandbox_supported

ALLOWED_PERMISSIONS = {"screen", "camera", "microphone", "filesystem", "network"}


@dataclass
class ProcessSpec:
    plugin_id: str
    command: List[str]
    cwd: Optional[str] = None
    env: Dict[str, str] = field(default_factory=dict)
    permissions: List[str] = field(default_factory=list)
    health_url: str = ""
    log_path: str = ""

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "ProcessSpec":
        plugin_id = str(raw.get("plugin_id") or "").strip()
        if not plugin_id:
            raise ValueError("plugin_id is required")
        command = raw.get("command")
        if isinstance(command, str):
            command = shlex.split(command)
        if not isinstance(command, list) or not command:
            raise ValueError("command must be a non-empty list")
        command = [str(x) for x in command]
        permissions = [str(x) for x in (raw.get("permissions") or [])]
        unknown = set(permissions) - ALLOWED_PERMISSIONS
        if unknown:
            raise ValueError(f"unknown permissions: {sorted(unknown)}")
        health = str(raw.get("health_url") or "").strip()
        if health:
            parsed = urllib.parse.urlparse(health)
            if parsed.scheme not in ("http", "https") or parsed.hostname not in (
                "127.0.0.1", "localhost", "::1"
            ):
                raise ValueError("health_url must be local http(s)")
        env = {str(k): str(v) for k, v in (raw.get("env") or {}).items()}
        return cls(
            plugin_id=plugin_id,
            command=command,
            cwd=str(raw.get("cwd") or "") or None,
            env=env,
            permissions=permissions,
            health_url=health,
            log_path=str(raw.get("log_path") or ""),
        )


@dataclass
class ProcessState:
    spec: ProcessSpec
    proc: Optional[subprocess.Popen] = None
    log_handle: Any = None
    started_at: float = 0.0
    starts: int = 0
    job: Any = None

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None


class PluginProcessManager:
    def __init__(self, specs: Dict[str, ProcessSpec], sandbox: bool = False,
                 memory_mb: int = 512, max_processes: int = 4):
        self.specs = dict(specs)
        self.states = {pid: ProcessState(spec=spec) for pid, spec in self.specs.items()}
        self.sandbox = sandbox
        self.memory_mb = max(1, int(memory_mb))
        self.max_processes = max(1, int(max_processes))
        self._lock = threading.RLock()

    @classmethod
    def from_file(cls, path: str | Path) -> "PluginProcessManager":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        specs = {}
        for row in raw.get("plugins") or []:
            spec = ProcessSpec.from_dict(row)
            specs[spec.plugin_id] = spec
        sandbox = raw.get("sandbox") or {}
        return cls(
            specs,
            sandbox=bool(sandbox.get("enabled", False)),
            memory_mb=int(sandbox.get("memory_mb", 512)),
            max_processes=int(sandbox.get("max_processes", 4)),
        )

    def _open_log(self, spec: ProcessSpec):
        if not spec.log_path:
            return subprocess.DEVNULL
        path = Path(spec.log_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path.open("a", encoding="utf-8")

    def start(self, plugin_id: str) -> Dict[str, Any]:
        spec = self.specs.get(plugin_id)
        if spec is None:
            return {"ok": False, "plugin_id": plugin_id, "error": "unknown plugin"}
        with self._lock:
            state = self.states[plugin_id]
            if state.running():
                return {"ok": True, "plugin_id": plugin_id, "state": "running",
                        "pid": state.proc.pid}
            if spec.cwd and not Path(spec.cwd).is_dir():
                return {"ok": False, "plugin_id": plugin_id, "error": "cwd not found"}
            env = dict(os.environ)
            env.update(spec.env)
            log_handle = self._open_log(spec)
            creationflags = 0
            if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
                creationflags = subprocess.CREATE_NO_WINDOW
            try:
                proc = subprocess.Popen(
                    spec.command,
                    cwd=spec.cwd or None,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=log_handle,
                    stderr=subprocess.STDOUT,
                    shell=False,
                    creationflags=creationflags,
                )
            except OSError as exc:
                if hasattr(log_handle, "close"):
                    log_handle.close()
                return {"ok": False, "plugin_id": plugin_id, "error": str(exc)[:300]}
            if self.sandbox:
                try:
                    job = WindowsJob(memory_mb=self.memory_mb,
                                     max_processes=self.max_processes)
                    job.assign(proc.pid)
                    state.job = job
                except OSError as exc:
                    proc.terminate()
                    proc.wait(timeout=3)
                    if hasattr(log_handle, "close"):
                        log_handle.close()
                    return {"ok": False, "plugin_id": plugin_id,
                            "error": "sandbox unavailable: " + str(exc)[:240]}
            state.proc = proc
            state.log_handle = log_handle if hasattr(log_handle, "close") else None
            state.started_at = time.time()
            state.starts += 1
            return {"ok": True, "plugin_id": plugin_id, "state": "running", "pid": proc.pid,
                    "sandbox": bool(state.job)}

    def stop(self, plugin_id: str, timeout: float = 5.0) -> Dict[str, Any]:
        with self._lock:
            state = self.states.get(plugin_id)
            if state is None:
                return {"ok": False, "plugin_id": plugin_id, "error": "unknown plugin"}
            proc = state.proc
            if proc is None or proc.poll() is not None:
                return {"ok": True, "plugin_id": plugin_id, "state": "stopped"}
            if state.job is not None:
                state.job.terminate()
            else:
                proc.terminate()
            try:
                proc.wait(timeout=max(0.1, float(timeout)))
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
            if state.job is not None:
                state.job.close()
                state.job = None
            if state.log_handle is not None:
                state.log_handle.close()
                state.log_handle = None
            state.proc = None
            return {"ok": True, "plugin_id": plugin_id, "state": "stopped",
                    "exit_code": proc.returncode}

    def restart(self, plugin_id: str) -> Dict[str, Any]:
        self.stop(plugin_id)
        return self.start(plugin_id)

    def status(self, plugin_id: Optional[str] = None) -> Dict[str, Any]:
        ids = [plugin_id] if plugin_id else sorted(self.states)
        rows = []
        for pid in ids:
            state = self.states.get(pid)
            if state is None:
                rows.append({"plugin_id": pid, "state": "unknown"})
                continue
            proc = state.proc
            rows.append({
                "plugin_id": pid,
                "state": "running" if state.running() else "stopped",
                "pid": proc.pid if state.running() else None,
                "exit_code": proc.poll() if proc is not None else None,
                "starts": state.starts,
                "permissions": state.spec.permissions,
                "sandbox": bool(state.job),
            })
        return {"plugins": rows}

    def health(self, plugin_id: str, timeout: float = 3.0) -> Dict[str, Any]:
        state = self.states.get(plugin_id)
        if state is None or not state.spec.health_url:
            return {"ok": False, "plugin_id": plugin_id, "error": "no health_url"}
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(state.spec.health_url, timeout=timeout) as response:
                body = response.read().decode("utf-8")
            return {"ok": True, "plugin_id": plugin_id,
                    "status": response.status,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                    "body": body[:1000]}
        except Exception as exc:
            return {"ok": False, "plugin_id": plugin_id, "error": str(exc)[:300]}

    def stop_all(self) -> Dict[str, Any]:
        return {"stopped": [pid for pid in sorted(self.states) if self.stop(pid)["ok"]]}


    def close(self) -> Dict[str, Any]:
        result = self.stop_all()
        return result
