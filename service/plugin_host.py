"""Standalone out-of-process observation host.

Plugins POST validated observations here.  The host owns a short-lived queue;
a caller can drain a session and pass the observations to /v1/decide.

This process is deliberately separate from the sidecar:
* no access to Chubbyfish state
* no affect/memory writes
* no plugin code loading
* in-memory TTL queue only
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

from chubbyfish.plugin_api import ObservationError, validate_observation
from chubbyfish.plugin_registry import PluginRegistry


@dataclass
class QueueItem:
    observation: Dict[str, Any]
    expires_at: float


@dataclass
class ObservationQueue:
    ttl_seconds: float = 300.0
    max_per_session: int = 64
    _items: Dict[str, List[QueueItem]] = field(default_factory=dict)
    _lock: threading.RLock = field(default_factory=threading.RLock)

    def put(self, session_id: str, observation: Dict[str, Any]) -> int:
        now = time.time()
        with self._lock:
            rows = [row for row in self._items.get(session_id, []) if row.expires_at > now]
            rows.append(QueueItem(observation=observation, expires_at=now + self.ttl_seconds))
            rows = rows[-self.max_per_session:]
            self._items[session_id] = rows
            return len(rows)

    def get(self, session_id: str) -> List[Dict[str, Any]]:
        now = time.time()
        with self._lock:
            rows = [row for row in self._items.get(session_id, []) if row.expires_at > now]
            if rows:
                self._items[session_id] = rows
            else:
                self._items.pop(session_id, None)
            return [dict(row.observation) for row in rows]

    def drain(self, session_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._items.pop(session_id, [])
        now = time.time()
        return [dict(row.observation) for row in rows if row.expires_at > now]

    def clear(self, session_id: str) -> None:
        with self._lock:
            self._items.pop(session_id, None)

    def status(self) -> Dict[str, Any]:
        now = time.time()
        with self._lock:
            sessions = {k: len([r for r in v if r.expires_at > now])
                        for k, v in self._items.items()}
        return {"sessions": len([v for v in sessions.values() if v]),
                "items": sum(sessions.values()), "ttl_seconds": self.ttl_seconds}


class PluginHostState:
    def __init__(self, manifest_dir: Optional[Path] = None):
        self.registry = PluginRegistry()
        self.queue = ObservationQueue()
        if manifest_dir and manifest_dir.is_dir():
            self.registry.load_directory(manifest_dir)

    def ingest(self, session_id: str, observation: Any) -> Dict[str, Any]:
        if not session_id:
            raise ObservationError("session_id is required")
        row = validate_observation(observation)
        count = self.queue.put(session_id, row)
        return {"ok": True, "session_id": session_id, "queued": count,
                "observation": row}

    def status(self) -> Dict[str, Any]:
        return {"ok": True, "mode": "out-of-process", "queue": self.queue.status(),
                "plugins": len(self.registry.list())}


class _Handler(BaseHTTPRequestHandler):
    server_version = "ChubbyfishPluginHost/0.1"
    state: PluginHostState
    token: str = ""

    def log_message(self, fmt: str, *args) -> None:
        return

    def _authorized(self) -> bool:
        if not self.token:
            return True
        header = self.headers.get("authorization", "")
        return secrets.compare_digest(header, "Bearer " + self.token)

    def _send(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json; charset=utf-8")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> Dict[str, Any]:
        length = int(self.headers.get("content-length", "0"))
        if length <= 0 or length > 65536:
            raise ValueError("invalid body size")
        data = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("body must be an object")
        return data

    def do_GET(self) -> None:
        if not self._authorized():
            self._send(401, {"error": "unauthorized"})
            return
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self._send(200, self.state.status())
        elif parsed.path == "/v1/plugins":
            self._send(200, {"plugins": self.state.registry.list()})
        elif parsed.path == "/v1/observations":
            query = parse_qs(parsed.query)
            session_id = (query.get("session_id") or [""])[0]
            if not session_id:
                self._send(400, {"error": "session_id is required"})
                return
            self._send(200, {"session_id": session_id,
                             "observations": self.state.queue.get(session_id)})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self) -> None:
        if not self._authorized():
            self._send(401, {"error": "unauthorized"})
            return
        parsed = urlparse(self.path)
        try:
            body = self._body()
            if parsed.path == "/v1/observations":
                action = str(body.get("action") or "push")
                session_id = str(body.get("session_id") or "")
                if action == "clear":
                    self.state.queue.clear(session_id)
                    self._send(200, {"ok": True, "session_id": session_id})
                    return
                if action == "drain":
                    self._send(200, {"session_id": session_id,
                                     "observations": self.state.queue.drain(session_id)})
                    return
                result = self.state.ingest(session_id, body.get("observation"))
                self._send(200, result)
            else:
                self._send(404, {"error": "not found"})
        except ObservationError as exc:
            self._send(400, {"error": str(exc)})
        except (ValueError, json.JSONDecodeError) as exc:
            self._send(400, {"error": str(exc)})

    def do_DELETE(self) -> None:
        if not self._authorized():
            self._send(401, {"error": "unauthorized"})
            return
        parsed = urlparse(self.path)
        if parsed.path == "/v1/observations":
            query = parse_qs(parsed.query)
            session_id = (query.get("session_id") or [""])[0]
            self.state.queue.clear(session_id)
            self._send(200, {"ok": True, "session_id": session_id})
        else:
            self._send(404, {"error": "not found"})


def make_server(host: str, port: int, state: PluginHostState, token: str = ""):
    handler = type("BoundHandler", (_Handler,), {"state": state, "token": token})
    return ThreadingHTTPServer((host, port), handler)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument("--manifest-dir", default="")
    parser.add_argument("--token", default=os.environ.get("CHUBBYFISH_PLUGIN_TOKEN", ""))
    args = parser.parse_args(argv)
    manifest_dir = Path(args.manifest_dir) if args.manifest_dir else None
    state = PluginHostState(manifest_dir)
    server = make_server(args.host, args.port, state, args.token)
    print(json.dumps({"ok": True, "host": args.host, "port": args.port,
                      "token": bool(args.token), **state.status()}, ensure_ascii=False))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
