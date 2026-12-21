"""Chubbyfish sidecar: HTTP/JSON service over the personality engine.

    python -m service.app --port 8765

Endpoints (all JSON, bind 127.0.0.1 by default):

    GET  /v1/health
    GET  /v1/personalities
    GET  /v1/plugins
    GET  /v1/perception?session_id=<id>
    POST /v1/perception {"session_id", "action": "observe|clear", "observation"?: {...}}
    GET  /v1/emotions?personality=<id>&user_id=<id>
    GET  /v1/future?personality=<id>
    POST /v1/future  {"personality"?, "action": "add|complete|cancel", ...}
    GET  /v1/development?personality=<id>
    POST /v1/development  {"personality"?, "action": "practice|life_event", ...}
    GET  /v1/body?personality=<id>
    POST /v1/body  {"personality"?, "action": "sleep|wake|update", "patch"?: {...}}
    GET  /v1/social?personality=<id>&person_id=<id>
    POST /v1/social  {"personality"?, "person_id", "action": "observe|set_warmth", ...}
    GET  /v1/user?personality=<id>&user_id=<id>
    POST /v1/user  {"personality"?, "user_id"?, "patch": {...}, "source"?, "confidence"?}
    GET  /v1/intentions?personality=<id>&status=<status>
    POST /v1/intentions  {"personality"?, "action", "text"?, "id"?, "due_at"?}
    GET  /v1/self?personality=<id>
    POST /v1/self        {"personality"?, "patch": {...}, "source"?, "confidence"?}
    GET  /v1/formulation?personality=<id>&session_id=<id>
    POST /v1/formulation {"personality"?, "session_id"?, "patch": {...}}
    POST /v1/safety/assess {"text"}
    GET  /v1/safety/plan?personality=<id>&session_id=<id>
    POST /v1/safety/plan {"personality"?, "session_id"?, "patch": {...}}
    GET  /v1/alliance?personality=<id>&session_id=<id>
    POST /v1/alliance {"personality"?, "session_id"?, "patch": {...}}
    POST /v1/alliance/event {"action": "rupture|repair", ...}
    GET  /v1/session?personality=<id>&session_id=<id>
    POST /v1/session {"personality"?, "session_id"?, "patch": {...}}
    POST /v1/session/close {"capsule": "...", "next_steps": [...]}
    GET  /v1/schema?personality=<id>&session_id=<id>
    POST /v1/schema {"personality"?, "session_id"?, "patch": {...}}
    POST /v1/perception/fuse {"observations": [{modality, channel, value, ...}]}
    POST /v1/perception/sensory {"observation": {chubbyfish.observation.v1}}
    POST /v1/web-search {"query", "provider"?, "count"?}
    POST /v1/decide      {"session_id"?, "personality"?, "text"|"scenario",
                          "events"?, "tool_available"?, "tool_result"?}
    POST /v1/explain     same inputs as /decide; exact decomposition (table only)
    GET  /v1/audit?run_id=<session>&limit=50
POST /v1/memory/recall {"session_id", "text", "k"?, "turn"?}
POST /v1/memory/admit  {"session_id", "text", "scenario"?, "affect"?}
POST /v1/memory/delete {"session_id", "memory_key"|"memory_id"|"text"}
POST /v1/memory/correct {"session_id", "memory_key", "text"}
    POST /v1/reset       {"session_id"}
    POST /v1/rotate      {"grace_hours"?} -> new bearer token; old token stays valid during grace

Per-turn cost: one JSON read/write to SQLite plus a 26-dim forward pass.
The service is intentionally dependency-free (stdlib http.server).
"""

from __future__ import annotations

import argparse
import hmac
import json
import math
import os
import re
import secrets
import sys
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

from chubbyfish import __version__
from chubbyfish.audit import AuditLogger
from chubbyfish.config import Config, ConfigError, contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.explain import ExplainUnavailable, explain_table
from chubbyfish.memory import PersonalityMemory
from chubbyfish.prompting import render_chat_anchor, render_directive
from chubbyfish.router import ScenarioRouter
from chubbyfish.types import EmotionEvent, StepInput

from .store import SessionStore

from .core import (
    ChubbyService,
    ServiceError,
    DEFAULT_PERSONALITY,
    _PERSONALITY_RE,
    _clamp_dt,
    _clamp_intensity,
)

MAX_BODY_BYTES = 64 * 1024
MEMORY_UI_PATH = Path(__file__).with_name("memory_ui.html")

class Handler(BaseHTTPRequestHandler):
    service: ChubbyService
    server_version = f"Chubbyfish/{__version__}"

    def _send(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, status: int, html: str) -> None:
        body = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        if length < 0 or length > MAX_BODY_BYTES:
            raise ServiceError("request body too large", 413)
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ServiceError(f"invalid JSON body: {exc}") from exc

    def _authorized(self) -> bool:
        if not self.service.auth_token:
            return True
        if self.path.split("?", 1)[0] == "/v1/health":
            return True
        header = self.headers.get("Authorization", "")
        token = header[7:] if header.lower().startswith("bearer ") else self.headers.get("X-Chubbyfish-Token", "")
        return self.service.authorized(token)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/memory/ui":
            try:
                self._send_html(200, MEMORY_UI_PATH.read_text(encoding="utf-8"))
            except OSError:
                self._send(404, {"error": "memory ui not found"})
            return
        if not self._authorized():
            self._send(401, {"error": "unauthorized"})
            return
        try:
            parsed = urlparse(self.path)
            if parsed.path == "/v1/health":
                self._send(200, {
                    "ok": True,
                    "version": __version__,
                    "sessions": self.service.store.count(),
                    "schema_version": self.service.store.schema_version(),
                })
            elif parsed.path == "/v1/plugins":
                self._send(200, self.service.plugins_list())
            elif parsed.path == "/v1/perception":
                query = parse_qs(parsed.query)
                session_id = (query.get("session_id") or [""])[0]
                self._send(200, self.service.perception_get({"session_id": session_id}))
            elif parsed.path == "/v1/emotions":
                query = parse_qs(parsed.query)
                personality = (query.get("personality") or [DEFAULT_PERSONALITY])[0]
                user_id = (query.get("user_id") or ["default"])[0]
                self._send(200, self.service.emotion_objects_get({
                    "personality": personality, "user_id": user_id,
                }))
            elif parsed.path == "/v1/future":
                query = parse_qs(parsed.query)
                personality = (query.get("personality") or [DEFAULT_PERSONALITY])[0]
                self._send(200, self.service.future_get({"personality": personality}))
            elif parsed.path == "/v1/development":
                query = parse_qs(parsed.query)
                personality = (query.get("personality") or [DEFAULT_PERSONALITY])[0]
                self._send(200, self.service.development_get({"personality": personality}))
            elif parsed.path == "/v1/body":
                query = parse_qs(parsed.query)
                personality = (query.get("personality") or [DEFAULT_PERSONALITY])[0]
                session_id = (query.get("session_id") or [""])[0]
                self._send(200, self.service.body_get({
                    "personality": personality, "session_id": session_id,
                }))
            elif parsed.path == "/v1/person":
                query = parse_qs(parsed.query)
                self._send(200, self.service.person_get({
                    "person_id": (query.get("person_id") or [""])[0],
                    "face": (query.get("face") or [""])[0],
                    "voice": (query.get("voice") or [""])[0],
                }))
            elif parsed.path == "/v1/social":
                query = parse_qs(parsed.query)
                self._send(200, self.service.social_get({k: v[0] for k, v in query.items()}))
            elif parsed.path == "/v1/user":
                query = parse_qs(parsed.query)
                personality = (query.get("personality") or [DEFAULT_PERSONALITY])[0]
                user_id = (query.get("user_id") or ["default"])[0]
                self._send(200, self.service.user_get({
                    "personality": personality, "user_id": user_id,
                }))
            elif parsed.path == "/v1/intentions":
                query = parse_qs(parsed.query)
                personality = (query.get("personality") or [DEFAULT_PERSONALITY])[0]
                status = (query.get("status") or [None])[0]
                self._send(200, self.service.intention_list({
                    "personality": personality, "status": status,
                }))
            elif parsed.path == "/v1/self":
                query = parse_qs(parsed.query)
                personality = (query.get("personality") or [DEFAULT_PERSONALITY])[0]
                self._send(200, self.service.self_get({"personality": personality}))
            elif parsed.path == "/v1/formulation":
                query = parse_qs(parsed.query)
                self._send(200, self.service.formulation_get({
                    "personality": (query.get("personality") or [DEFAULT_PERSONALITY])[0],
                    "session_id": (query.get("session_id") or [""])[0],
                }))
            elif parsed.path == "/v1/safety/plan":
                query = parse_qs(parsed.query)
                self._send(200, self.service.safety_plan_get({
                    "personality": (query.get("personality") or [DEFAULT_PERSONALITY])[0],
                    "session_id": (query.get("session_id") or [""])[0],
                }))
            elif parsed.path == "/v1/alliance":
                query = parse_qs(parsed.query)
                self._send(200, self.service.alliance_get({
                    "personality": (query.get("personality") or [DEFAULT_PERSONALITY])[0],
                    "session_id": (query.get("session_id") or [""])[0],
                }))
            elif parsed.path == "/v1/session":
                query = parse_qs(parsed.query)
                self._send(200, self.service.session_get({
                    "personality": (query.get("personality") or [DEFAULT_PERSONALITY])[0],
                    "session_id": (query.get("session_id") or [""])[0],
                }))
            elif parsed.path == "/v1/schema":
                query = parse_qs(parsed.query)
                self._send(200, self.service.schema_get({
                    "personality": (query.get("personality") or [DEFAULT_PERSONALITY])[0],
                    "session_id": (query.get("session_id") or [""])[0],
                }))
            elif parsed.path == "/v1/personalities":
                self._send(200, {"personalities": self.service.personalities()})
            elif parsed.path == "/v1/weights":
                query = parse_qs(parsed.query)
                personality = (query.get("personality") or [DEFAULT_PERSONALITY])[0]
                self._send(200, self.service.weights(personality))
            elif parsed.path == "/v1/telemetry":
                query = parse_qs(parsed.query)
                self._send(200, self.service.telemetry({
                    "session_id": (query.get("session_id") or ["pet:main"])[0],
                    "personality": (query.get("personality") or [DEFAULT_PERSONALITY])[0],
                }))
            elif parsed.path == "/v1/audit":
                query = parse_qs(parsed.query)
                run_id = (query.get("run_id") or [None])[0]
                limit = int((query.get("limit") or ["50"])[0])
                self._send(200, {"records": self.service.audit(run_id, limit)})
            else:
                self._send(404, {"error": f"unknown path {parsed.path}"})
        except ServiceError as exc:
            self._send(exc.status, {"error": str(exc)})
        except Exception as exc:  # pragma: no cover - defensive
            sys.stderr.write(f"[chubbyfish] internal error: {type(exc).__name__}: {exc}\n")
            self._send(500, {"error": "internal error"})

    def do_POST(self) -> None:  # noqa: N802
        if not self._authorized():
            self._send(401, {"error": "unauthorized"})
            return
        try:
            payload = self._read_json()
            if self.path == "/v1/perception":
                self._send(200, self.service.perception_update(payload))
            elif self.path == "/v1/future":
                self._send(200, self.service.future_update(payload))
            elif self.path == "/v1/development":
                self._send(200, self.service.development_update(payload))
            elif self.path == "/v1/body":
                self._send(200, self.service.body_update(payload))
            elif self.path == "/v1/person":
                self._send(200, self.service.person_update(payload))
            elif self.path == "/v1/social":
                self._send(200, self.service.social_update(payload))
            elif self.path == "/v1/user":
                self._send(200, self.service.user_update(payload))
            elif self.path == "/v1/intentions":
                self._send(200, self.service.intention_update(payload))
            elif self.path == "/v1/self":
                self._send(200, self.service.self_update(payload))
            elif self.path == "/v1/formulation":
                self._send(200, self.service.formulation_update(payload))
            elif self.path == "/v1/safety/assess":
                self._send(200, self.service.safety_assess(payload))
            elif self.path == "/v1/safety/plan":
                self._send(200, self.service.safety_plan_update(payload))
            elif self.path == "/v1/alliance":
                self._send(200, self.service.alliance_update(payload))
            elif self.path == "/v1/alliance/event":
                self._send(200, self.service.alliance_event(payload))
            elif self.path == "/v1/session":
                self._send(200, self.service.session_update(payload))
            elif self.path == "/v1/session/close":
                self._send(200, self.service.session_close(payload))
            elif self.path == "/v1/schema":
                self._send(200, self.service.schema_update(payload))
            elif self.path == "/v1/perception/fuse":
                self._send(200, self.service.perception_fuse(payload))
            elif self.path == "/v1/perception/sensory":
                self._send(200, self.service.perception_sensory(payload))
            elif self.path == "/v1/web-search":
                self._send(200, self.service.web_search(payload))
            elif self.path == "/v1/decide":
                self._send(200, self.service.decide(payload))
            elif self.path == "/v1/explain":
                self._send(200, self.service.explain(payload))
            elif self.path == "/v1/memory/recall":
                self._send(200, self.service.memory_recall(payload))
            elif self.path == "/v1/memory/search":
                self._send(200, self.service.memory_search(payload))
            elif self.path == "/v1/memory/admit":
                self._send(200, self.service.memory_admit(payload))
            elif self.path == "/v1/memory/delete":
                self._send(200, self.service.memory_delete(payload))
            elif self.path == "/v1/memory/correct":
                self._send(200, self.service.memory_correct(payload))
            elif self.path == "/v1/memory/flag":
                self._send(200, self.service.memory_flag(payload))
            elif self.path == "/v1/memory/candidates":
                self._send(200, self.service.memory_candidates(payload))
            elif self.path == "/v1/memory/candidates/export":
                self._send(200, self.service.memory_candidates_export(payload))
            elif self.path == "/v1/memory/candidate":
                self._send(200, self.service.memory_candidate_add(payload))
            elif self.path == "/v1/memory/candidate/edit":
                self._send(200, self.service.memory_candidate_edit(payload))
            elif self.path == "/v1/memory/candidate/promote":
                self._send(200, self.service.memory_candidate_promote(payload))
            elif self.path == "/v1/memory/candidate/dismiss":
                self._send(200, self.service.memory_candidate_dismiss(payload))
            elif self.path == "/v1/affect":
                self._send(200, self.service.affect_tick(payload))
            elif self.path == "/v1/reset":
                self._send(200, self.service.reset(str(payload.get("session_id", ""))))
            elif self.path == "/v1/rotate":
                grace = payload.get("grace_hours", 24)
                self._send(200, self.service.rotate_token(float(grace)))
            else:
                self._send(404, {"error": f"unknown path {self.path}"})
        except ConfigError as exc:
            self._send(400, {"error": str(exc)})
        except ServiceError as exc:
            self._send(exc.status, {"error": str(exc)})
        except ValueError as exc:
            self._send(400, {"error": str(exc)})
        except Exception as exc:  # pragma: no cover - defensive
            sys.stderr.write(f"[chubbyfish] internal error: {type(exc).__name__}: {exc}\n")
            self._send(500, {"error": "internal error"})

    def log_message(self, fmt: str, *args: Any) -> None:  # keep stdout clean
        return


def make_server(service: ChubbyService, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"service": service})
    return ThreadingHTTPServer((host, port), handler)


def main() -> int:
    ap = argparse.ArgumentParser(description="Chubbyfish sidecar (HTTP/JSON)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--contracts", default=None)
    ap.add_argument("--db", default="out/sessions.db")
    ap.add_argument("--audit", default="out/audit.jsonl")
    ap.add_argument("--rate-limit", type=int, default=60,
                    help="max decide calls per session per minute (0 disables)")
    ap.add_argument("--global-rate-limit", type=int, default=600,
                    help="max decide calls per minute across sessions (0 disables)")
    ap.add_argument("--token", default=None, help="bearer token (default: env or ~/.dsh/chubbyfish/sidecar.token)")
    ap.add_argument("--token-file", default=None, help="path to the bearer token file")
    ap.add_argument("--no-auth", action="store_true", help="disable bearer-token auth (local debugging only)")
    ap.add_argument("--retention-days", type=int, default=180,
                    help="drop audit/memory rows older than this many days (0 disables)")
    ap.add_argument("--memory-max-rows", type=int, default=5000,
                    help="global cap on personality memory rows")
    ap.add_argument("--observation-host", default=os.environ.get("CHUBBYFISH_OBSERVATION_HOST", ""),
                    help="optional out-of-process observation host, e.g. http://127.0.0.1:8767")
    ap.add_argument("--observation-token", default=os.environ.get("CHUBBYFISH_PLUGIN_TOKEN", ""),
                    help="bearer token for the observation host")
    ap.add_argument("--observation-token-file", default="",
                    help="read the observation host token from a file")
    ap.add_argument("--observation-timeout-s", type=float, default=1.5)
    ap.add_argument("--no-observation", action="store_true",
                    help="disable auto-drain of observations")
    args = ap.parse_args()
    observation_token = args.observation_token
    if args.observation_token_file:
        observation_token = Path(args.observation_token_file).expanduser().read_text(
            encoding="utf-8").strip()

    service = ChubbyService(
        contracts=args.contracts,
        db_path=args.db,
        audit_path=args.audit,
        rate_limit_per_minute=args.rate_limit,
        global_per_minute=args.global_rate_limit,
        auth_token="" if args.no_auth else args.token,
        token_path=args.token_file,
        retention_days=args.retention_days,
        memory_max_rows=args.memory_max_rows,
        observation_host=None if args.no_observation else args.observation_host,
        observation_token=observation_token,
        observation_timeout_s=args.observation_timeout_s,
    )
    server = make_server(service, args.host, args.port)
    print(f"Chubbyfish {__version__} listening on http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        service.store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
