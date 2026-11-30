"""Chubbyfish sidecar: HTTP/JSON service over the personality engine.

    python -m service.app --port 8765

Endpoints (all JSON, bind 127.0.0.1 by default):

    GET  /v1/health
    GET  /v1/personalities
    POST /v1/decide      {"session_id"?, "personality"?, "text"|"scenario",
                          "events"?, "tool_available"?, "tool_result"?}
    POST /v1/explain     same inputs as /decide; exact decomposition (table only)
    GET  /v1/audit?run_id=<session>&limit=50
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

DEFAULT_PERSONALITY = "chubby_calm"
MAX_BODY_BYTES = 64 * 1024
DEFAULT_TOKEN_PATH = Path.home() / ".dsh" / "chubbyfish" / "sidecar.token"
_PERSONALITY_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _write_secret(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    try:
        os.chmod(temporary, 0o600)
    except OSError:
        pass
    os.replace(temporary, path)


def _token_state_path(path: Path) -> Path:
    return path.with_name(path.name + ".previous.json")


def _read_token_state(path: Path) -> Dict[str, Any]:
    try:
        data = json.loads(_token_state_path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _load_previous(path: Path) -> List[Dict[str, str]]:
    state = _read_token_state(path)
    now = datetime.now(timezone.utc)
    active = []
    for item in state.get("previous", []):
        if not isinstance(item, dict):
            continue
        token = str(item.get("token", ""))
        expires = str(item.get("expires_at", ""))
        try:
            when = datetime.fromisoformat(expires)
        except ValueError:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        if token and when > now:
            active.append({"token": token, "expires_at": expires})
    return active


def _save_token_state(path: Path, primary: str, previous: List[Dict[str, str]]) -> None:
    _write_secret(_token_state_path(path), json.dumps({
        "primary": primary,
        "previous": previous,
    }, ensure_ascii=False, indent=2) + "\n")


def _load_or_create_token(explicit: Optional[str], path: Path) -> str:
    if explicit is not None:
        return str(explicit)
    env = os.environ.get("CHUBBYFISH_TOKEN")
    if env:
        return env
    try:
        if path.exists():
            token = path.read_text(encoding="utf-8").strip()
            if token:
                return token
        state = _read_token_state(path)
        if state.get("primary"):
            token = str(state["primary"])
            _write_secret(path, token)
            return token
        token = secrets.token_urlsafe(24)
        _write_secret(path, token)
        return token
    except OSError:
        sys.stderr.write(
            "[chubbyfish] could not persist sidecar token; set CHUBBYFISH_TOKEN for clients\n"
        )
        return secrets.token_urlsafe(24)


def _clamp_number(value: Any, low: float, high: float, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(number):
        return default
    return max(low, min(high, number))


def _clamp_dt(value: Any) -> float:
    return _clamp_number(value, 0.1, 10.0, 1.0)


def _clamp_intensity(value: Any) -> float:
    return _clamp_number(value, 0.0, 2.0, 1.0)


def _unit_feedback(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return max(-1.0, min(1.0, number))


_POSITIVE_WORDS = (
    "聪明", "谢谢", "喜欢你", "好喜欢", "厉害", "棒", "可爱", "辛苦", "乖", "爱你",
    "么么", "好棒", "开心", "人才", "温柔", "好听", "谢啦",
)
_NEGATIVE_WORDS = (
    "不喜欢", "笨", "蠢", "滚", "烦", "讨厌", "闭嘴", "没用", "生气", "凶", "坏",
    "垃圾", "难听",
)


def _text_feedback(text: str) -> float:
    positive = sum(1 for word in _POSITIVE_WORDS if word in text)
    negative = sum(1 for word in _NEGATIVE_WORDS if word in text)
    if positive == 0 and negative == 0:
        return 0.0
    return max(-1.0, min(1.0, (positive - negative) / 2))


class ServiceError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


class ChubbyService:
    def __init__(
        self,
        contracts: Optional[str | Path] = None,
        db_path: str | Path = "out/sessions.db",
        audit_path: Optional[str | Path] = None,
        memory_path: Optional[str | Path] = None,
        rate_limit_per_minute: int = 60,
        global_per_minute: int = 600,
        auth_token: Optional[str] = None,
        token_path: Optional[str | Path] = None,
        retention_days: int = 180,
        memory_max_rows: int = 5000,
    ) -> None:
        self.contracts = Path(contracts) if contracts else contracts_dir()
        self._configs: Dict[str, Config] = {}
        self.store = SessionStore(db_path)
        self.audit_path = Path(audit_path) if audit_path else self.contracts.parent / "out" / "audit.jsonl"
        self.memory = PersonalityMemory(
            memory_path or self.contracts.parent / "out" / "personality_memory.jsonl",
            max_total_rows=memory_max_rows,
        )
        self._locks: Dict[str, threading.Lock] = {}
        self._guard = threading.Lock()
        self.rate_limit_per_minute = max(0, int(rate_limit_per_minute))
        self.global_per_minute = max(0, int(global_per_minute))
        self._rate: Dict[str, deque] = {}
        self._rate_global: deque = deque()
        self._rate_lock = threading.Lock()
        self.token_path = Path(token_path) if token_path else DEFAULT_TOKEN_PATH
        self.auth_token = _load_or_create_token(auth_token, self.token_path)
        self._previous_tokens = _load_previous(self.token_path)
        self._token_lock = threading.Lock()
        if retention_days > 0:
            self.memory.prune(retention_days)
            AuditLogger.prune(self.audit_path, retention_days)
            for index in range(1, AuditLogger.KEEP_GENERATIONS + 1):
                AuditLogger.prune(Path(f"{self.audit_path}.{index}"), retention_days)

    # -- config ----------------------------------------------------------
    def config(self, personality_id: str) -> Config:
        if not _PERSONALITY_RE.fullmatch(str(personality_id)):
            raise ServiceError(f"invalid personality id {personality_id!r}", 400)
        if personality_id not in self._configs:
            path = self.contracts / "personalities" / f"{personality_id}.json"
            if not path.exists():
                raise ServiceError(f"unknown personality {personality_id!r}", 404)
            self._configs[personality_id] = load_config(path, self.contracts / "behavior_codemap.json")
        return self._configs[personality_id]

    def authorized(self, token: str) -> bool:
        if not self.auth_token:
            return True
        if hmac.compare_digest(token, self.auth_token):
            return True
        now = datetime.now(timezone.utc)
        with self._token_lock:
            active = []
            for item in self._previous_tokens:
                try:
                    when = datetime.fromisoformat(item["expires_at"])
                except (KeyError, ValueError):
                    continue
                if when.tzinfo is None:
                    when = when.replace(tzinfo=timezone.utc)
                if when > now:
                    active.append(item)
                    if hmac.compare_digest(token, item.get("token", "")):
                        return True
            self._previous_tokens = active
        return False

    def rotate_token(self, grace_hours: float = 24.0) -> Dict[str, Any]:
        if not self.auth_token:
            raise ServiceError("auth is disabled", 409)
        grace = max(0.0, min(168.0, float(grace_hours)))
        with self._token_lock:
            new_token = secrets.token_urlsafe(24)
            expires = datetime.now(timezone.utc) + timedelta(hours=grace)
            previous = [{"token": self.auth_token, "expires_at": expires.isoformat()}]
            previous.extend(self._previous_tokens)
            try:
                _write_secret(self.token_path, new_token)
                _save_token_state(self.token_path, new_token, previous)
            except OSError as exc:
                raise ServiceError(f"could not persist rotated token: {exc}", 500) from exc
            self.auth_token = new_token
            self._previous_tokens = previous
            return {
                "ok": True,
                "token": new_token,
                "previous_expires_at": expires.isoformat(),
                "grace_hours": grace,
            }

    def personalities(self) -> List[Dict[str, Any]]:
        out = []
        for path in sorted((self.contracts / "personalities").glob("*.json")):
            cfg = self.config(path.stem)
            out.append({
                "id": cfg.personality_id,
                "label": cfg.personality_label,
                "traits": cfg.initial_traits(),
                "scenarios": list(cfg.scenario_ids),
                "behaviors": list(cfg.behaviors),
                "config_digest": cfg.digest,
            })
        return out

    def weights(self, personality_id: str = DEFAULT_PERSONALITY) -> Dict[str, Any]:
        cfg = self.config(personality_id)
        block = (cfg.adaptive_cfg.get("weights") or {})
        return {
            "personality": personality_id,
            "active": cfg.adaptive_cfg.get("active_weights", "policy" if block else "codemap"),
            "sets": {
                name: {"version": entry.get("version"), "source": entry.get("source")}
                for name, entry in block.items()
            },
        }

    def _lock(self, session_id: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(session_id, threading.Lock())

    def _check_rate(self, session_id: str) -> None:
        if self.rate_limit_per_minute <= 0 and self.global_per_minute <= 0:
            return
        now = time.monotonic()
        cutoff = now - 60.0
        with self._rate_lock:
            while self._rate_global and self._rate_global[0] < cutoff:
                self._rate_global.popleft()
            if self.global_per_minute > 0 and len(self._rate_global) >= self.global_per_minute:
                raise ServiceError("global rate limit exceeded", 429)
            bucket = self._rate.setdefault(session_id, deque())
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if self.rate_limit_per_minute > 0 and len(bucket) >= self.rate_limit_per_minute:
                raise ServiceError("session rate limit exceeded", 429)
            bucket.append(now)
            self._rate_global.append(now)

    # -- decide ----------------------------------------------------------
    def decide(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(payload.get("session_id") or uuid.uuid4().hex[:16])
        self._check_rate(session_id)
        existing = self.store.get(session_id)
        requested = payload.get("personality")
        if existing and requested and requested != existing["personality"]:
            raise ServiceError(
                f"session {session_id!r} is bound to {existing['personality']!r}, got {requested!r}", 409
            )
        personality = existing["personality"] if existing else (requested or DEFAULT_PERSONALITY)
        cfg = self.config(personality)

        text = payload.get("text")
        scenario = payload.get("scenario")
        if not text and not scenario:
            raise ServiceError("provide either 'text' or 'scenario'")

        events = [
            EmotionEvent(str(e["type"]), _clamp_intensity(e.get("intensity", 1.0)))
            for e in payload.get("events", [])
        ]
        feedback: Dict[str, float] = {}
        for key, value in (payload.get("feedback") or {}).items():
            if key not in ("explicit", "task", "text"):
                continue
            unit = _unit_feedback(value)
            if unit is not None:
                feedback[str(key)] = unit
        if (not feedback and payload.get("auto_feedback") is True and text
                and len(str(text)) <= 160 and not str(text).lstrip().startswith("【")):
            inferred = _text_feedback(str(text))
            if inferred:
                feedback["text"] = inferred
        backend = payload.get("backend", "table")
        if backend not in ("table", "mlp"):
            raise ServiceError(f"unknown backend {backend!r}")

        with self._lock(session_id):
            engine = PersonalityEngine(
                cfg,
                backend=backend,
                seed=payload.get("seed"),
                audit_path=self.audit_path,
                run_id=session_id,
                weights=payload.get("weights"),
                memory=self.memory,
            )
            try:
                if existing:
                    engine.restore_state(existing["state"])
                if scenario:
                    out = engine.step(StepInput(
                        scenario=str(scenario),
                        turn=engine.turn,
                        events=events,
                        context_summary=str(payload.get("context_summary", "")),
                        tool_available=bool(payload.get("tool_available", True)),
                        dt_turns=_clamp_dt(payload.get("dt_turns", 1.0)),
                        scenario_meta={"matched": "explicit", "confidence": 1.0},
                        feedback=feedback or None,
                    ))
                else:
                    out = engine.step_message(
                        str(text),
                        events=events,
                        tool_available=bool(payload.get("tool_available", True)),
                        tool_result=bool(payload.get("tool_result", False)),
                        context_summary=str(payload.get("context_summary", "")),
                        dt_turns=_clamp_dt(payload.get("dt_turns", 1.0)),
                        feedback=feedback or None,
                    )
                state = engine.export_state()
            finally:
                engine.close()

        self.store.upsert(session_id, personality, state)
        result = out.as_dict()
        result.update({
            "session_id": session_id,
            "personality": personality,
            "route": result.pop("scenario_meta", {}),
            "config_digest": cfg.digest,
        })
        result["behavior_label"] = cfg.raw["behaviors"]["definitions"][out.behavior].get("label", out.behavior)
        result["directive"] = render_directive(
            out, cfg, str(payload.get("context_summary", "")), out.memories
        )
        result["chat_directive"] = render_chat_anchor(
            out, cfg, str(payload.get("context_summary", "")), out.memories
        )
        return result

    # -- explain ---------------------------------------------------------
    def explain(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = payload.get("session_id")
        existing = self.store.get(str(session_id)) if session_id else None
        personality = (existing["personality"] if existing else payload.get("personality")) or DEFAULT_PERSONALITY
        cfg = self.config(personality)
        if payload.get("backend", "table") != "table":
            raise ServiceError("explain is only exact for the table backend", 409)

        state = existing["state"] if existing else {}
        traits = state.get("traits") or cfg.initial_traits()
        affect = state.get("affect") or {}
        valence = float(affect.get("valence", cfg.affect_cfg["reference"]["valence"]))
        arousal = float(affect.get("arousal", cfg.affect_cfg["reference"]["arousal"]))

        scenario = payload.get("scenario")
        if not scenario:
            text = payload.get("text")
            if not text:
                raise ServiceError("provide 'scenario' or 'text'")
            route = ScenarioRouter(cfg).route(
                str(text),
                tool_result=bool(payload.get("tool_result", False)),
                prev_scenario=state.get("prev_scenario"),
            )
            scenario = route.scenario
            route_meta = route.as_dict()
        else:
            route_meta = {"matched": "explicit", "confidence": 1.0}

        explanation = explain_table(
            cfg, traits=traits, scenario=str(scenario),
            valence=valence, arousal=arousal,
            first_turn=bool(payload.get("first_turn", False)),
        )
        explanation["route"] = route_meta
        explanation["personality"] = personality
        explanation["decomposition"] = "base + trait + affect + context; adaptive/appraisal bias is not included"
        if session_id:
            last = AuditLogger.tail_matching(
                self.audit_path, 1, lambda row: row.get("run_id") == str(session_id)
            )
            if last:
                row = last[-1]
                actual = row.get("utilities") or row.get("logits") or {}
                ordered = sorted(actual.items(), key=lambda item: item[1], reverse=True)
                explanation["last_decision"] = {
                    "turn": row.get("turn"),
                    "scenario": row.get("scenario"),
                    "sampled": row.get("sampled"),
                    "utilities": actual,
                    "eliminated_by": row.get("eliminated_by") or {},
                    "elimination_steps": row.get("elimination_steps") or [],
                    "utility_gap": (
                        round(ordered[0][1] - ordered[1][1], 6) if len(ordered) > 1 else 0.0
                    ),
                }
        return explanation

    # -- audit / reset ---------------------------------------------------
    def audit(self, run_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        bounded = max(1, min(limit, 500))
        predicate = (lambda row: row.get("run_id") == run_id) if run_id else None
        rows = AuditLogger.tail_matching(self.audit_path, bounded, predicate)
        return rows[-bounded:]

    def reset(self, session_id: str) -> Dict[str, Any]:
        deleted = self.store.delete(session_id)
        return {"session_id": session_id, "deleted": deleted}


# -- HTTP layer ----------------------------------------------------------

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
            elif parsed.path == "/v1/personalities":
                self._send(200, {"personalities": self.service.personalities()})
            elif parsed.path == "/v1/weights":
                query = parse_qs(parsed.query)
                personality = (query.get("personality") or [DEFAULT_PERSONALITY])[0]
                self._send(200, self.service.weights(personality))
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
            if self.path == "/v1/decide":
                self._send(200, self.service.decide(payload))
            elif self.path == "/v1/explain":
                self._send(200, self.service.explain(payload))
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
    args = ap.parse_args()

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
