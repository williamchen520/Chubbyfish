"""Business layer: sessions, decide/explain/audit, token auth state."""

from __future__ import annotations

import hmac
import json
import math
import os
import random
import re
import secrets
import threading
import time
import uuid
from collections import deque
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from chubbyfish import __version__
from chubbyfish import admission
from chubbyfish.audit import AuditLogger
from chubbyfish.config import Config, ConfigError, contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.explain import ExplainUnavailable, explain_table
from chubbyfish.formulation import FormulationStore
from chubbyfish import safety
from chubbyfish.alliance import AllianceStore
from chubbyfish.session_memory import SessionMemoryStore
from chubbyfish.schema_memory import SchemaMemoryStore
from chubbyfish import clinical_context as clinical_context_module
from chubbyfish import multimodal as multimodal_module
from chubbyfish import network_observation
from integrations.sensory_multimodal import observations_from_sensory
from service import web_search_worker
from chubbyfish.memory import (
    PersonalityMemory,
    StructMem,
    heuristic_extract,
    heuristic_summarizer,
    memory_importance,
)
from chubbyfish.memory.sync import append as append_memory_event
from chubbyfish.memory.export import render_candidates_markdown
from chubbyfish import intention as intention_module
from chubbyfish import self_model as self_model_module
from chubbyfish import user_model as user_model_module
from chubbyfish import body_state as body_state_module
from chubbyfish import emotion as emotion_module
from chubbyfish import development as development_module
from chubbyfish import future as future_module
from chubbyfish import identity as identity_module
from chubbyfish import social as social_module
from chubbyfish import person as person_module
from chubbyfish import perception as perception_module
from chubbyfish import plugin_api as plugin_api_module
from chubbyfish.plugin_registry import PluginRegistry
from chubbyfish.plugin_host import PluginHost
from chubbyfish.observation_client import ObservationClient
from chubbyfish.prompting import render_chat_anchor, render_directive
from chubbyfish.router import ScenarioRouter
from chubbyfish.types import EmotionEvent, EventEnvelope, StepInput
from .store import SessionStore
from .tokens import (
    DEFAULT_TOKEN_PATH,
    _load_or_create_token,
    _load_previous,
    _save_token_state,
    _write_secret,
)

DEFAULT_PERSONALITY = "chubby_calm"

_PERSONALITY_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _clamp_number(value: Any, low: float, high: float, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(number):
        return default
    return max(low, min(high, number))


def _local_hour(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number % 24.0


def _clamp_elapsed(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number < 0:
        return None
    return number


def _parse_timestamp(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _elapsed_since(existing: Optional[Dict[str, Any]], payload: Dict[str, Any]) -> Optional[float]:
    """Return real elapsed seconds from an explicit value or persisted timestamp.

    ``dt_turns`` is only a fallback when there is no timestamp (for example a
    brand-new session or an old caller).
    """
    if "elapsed_seconds" in payload:
        return _clamp_elapsed(payload.get("elapsed_seconds"))
    if not existing:
        return None
    # Wall clock wins for an existing session; dt_turns is only a fallback
    # for callers without a persisted timestamp (and for new sessions).
    previous = _parse_timestamp(existing.get("updated_at"))
    if previous is None:
        return None
    now = datetime.now(timezone.utc)
    if previous.tzinfo is None:
        previous = previous.replace(tzinfo=timezone.utc)
    return max(0.0, (now - previous).total_seconds())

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
        observation_host: Optional[str] = None,
        observation_token: str = "",
        observation_timeout_s: float = 1.5,
    ) -> None:
        self.contracts = Path(contracts) if contracts else contracts_dir()
        self._configs: Dict[str, Config] = {}
        self.store = SessionStore(db_path)
        self.audit_path = Path(audit_path) if audit_path else self.contracts.parent / "out" / "audit.jsonl"
        self.memory_sync_path = self.audit_path.parent / "memory_sync.jsonl"
        self.self_model_audit_path = self.audit_path.parent / "self_model_audit.jsonl"
        self.intention_audit_path = self.audit_path.parent / "intention_audit.jsonl"
        self.user_model_audit_path = self.audit_path.parent / "user_model_audit.jsonl"
        self.body_audit_path = self.audit_path.parent / "body_audit.jsonl"
        self.development_audit_path = self.audit_path.parent / "development_audit.jsonl"
        self.future_audit_path = self.audit_path.parent / "future_audit.jsonl"
        self.memory = PersonalityMemory(
            memory_path or self.contracts.parent / "out" / "personality_memory.jsonl",
            max_total_rows=memory_max_rows,
        )
        self.formulation = FormulationStore(self.audit_path.parent / "formulations.jsonl")
        self.safety_plan = safety.SafetyPlanStore(self.audit_path.parent / "safety_plans.jsonl")
        self.alliance = AllianceStore(self.audit_path.parent / "alliances.jsonl")
        self.session_memory = SessionMemoryStore(self.audit_path.parent / "session_memory.jsonl")
        self.schema_memory = SchemaMemoryStore(self.audit_path.parent / "schemas.jsonl")
        self.plugins = PluginRegistry()
        plugin_dir = self.contracts / "plugins"
        if plugin_dir.is_dir():
            try:
                self.plugins.load_directory(plugin_dir)
            except Exception:
                pass
        self.plugin_host = PluginHost(self.plugins)
        self.observation_client = (
            ObservationClient(observation_host, observation_token, observation_timeout_s)
            if observation_host else None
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

    def _resolve_person(self, user_id: str, user_model: Dict[str, Any]):
        """Load/sync the stable person identity for this user."""
        person_id = str(user_model.get("person_id") or f"person:{user_id}")
        stored = self.store.get_person(person_id)
        person = person_module.normalize(stored, person_id)
        identity = user_model.get("identity") or {}
        name = str(identity.get("name") or "").strip()
        identity_stamp = str(identity.get("updated_at") or "")
        if name and (not person.get("canonical_name") or identity_stamp > str(person.get("updated_at") or "")):
            person = person_module.apply_patch(
                person, {"canonical_name": name},
                source=str(identity.get("source") or "stated"),
                confidence=float(identity.get("confidence", 0.9) or 0.9),
            )
        if person.get("canonical_name"):
            user_model["display_name"] = person["canonical_name"]
        user_model["person_id"] = person_id
        self.store.upsert_person(person)
        self.store.upsert_user_model(user_model)
        return person, user_model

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
        self.memory.configure_ftt(cfg.memory_cfg.get("ftt", {}))
        self.memory.configure_tagging(cfg.memory_cfg.get("tagging", {}))
        self.memory.configure_zeigarnik(cfg.memory_cfg.get("zeigarnik", {}))
        self.memory.configure_context(cfg.memory_cfg.get("context", {}))
        self.memory.configure_rif(cfg.memory_cfg.get("rif", {}))
        self_record = self.store.get_self_model(personality)
        self_model = self_model_module.normalize(
            self_record, personality, cfg.display_name
        )
        user_id = str(payload.get("user_id") or "default")[:64]
        if not re.fullmatch(r"[A-Za-z0-9_.:@-]{1,64}", user_id):
            raise ServiceError("invalid user_id", 400)
        user_model = user_model_module.normalize(
            self.store.get_user_model(personality, user_id), personality, user_id
        )
        person_identity, user_model = self._resolve_person(user_id, user_model)
        local_hour = _local_hour(payload.get("local_hour"))
        regulation = str(payload.get("regulation") or "auto")
        elapsed_seconds = _elapsed_since(existing, payload)
        if elapsed_seconds is not None:
            elapsed_seconds = min(
                elapsed_seconds,
                float(cfg.temporal_cfg.get("max_gap_seconds", 259200.0)),
            )
        prior_attention = list((existing or {}).get("state", {}).get("attention") or [])
        prior_emotions = list((existing or {}).get("state", {}).get("emotion_episodes") or [])
        longterm_emotions = emotion_module.decay_episodes(
            self.store.list_emotion_objects(personality, user_id),
            half_life_hours=float(cfg.raw.get("emotion", {}).get("longterm_half_life_hours", 48.0)),
        )
        if prior_emotions:
            prior_emotions = emotion_module.merge(
                prior_emotions, longterm_emotions, dt=0.0,
                half_life_turns=float(cfg.raw.get("emotion", {}).get("episode_half_life_turns", 6.0)),
                max_episodes=int(cfg.raw.get("emotion", {}).get("max_episodes", 8)),
            )
        elif longterm_emotions:
            prior_emotions = longterm_emotions
        screen_percepts = perception_module.active(
            self.store.get_screen_percepts(session_id)
        )
        bridge_observations = []
        if self.observation_client is not None:
            bridge_observations = self.observation_client.drain(session_id)
        raw_observations = list(payload.get("observations") or []) + bridge_observations
        try:
            observations, observation_percepts = self.plugin_host.ingest(raw_observations)
        except plugin_api_module.ObservationError as exc:
            raise ServiceError(str(exc), 400) from exc
        sensory_rows = []
        for raw in raw_observations:
            if not isinstance(raw, dict):
                continue
            source = str(raw.get("source") or "")
            if source.startswith("sensory") or str(raw.get("modality") or "") in ("face", "voice", "fusion"):
                try:
                    sensory_rows.extend(observations_from_sensory(raw))
                except (TypeError, ValueError):
                    continue
        multimodal_view = multimodal_module.fuse(sensory_rows)
        multimodal_view["sensory_observations"] = len(sensory_rows)
        body = body_state_module.normalize(
            self.store.get_body_state(personality, session_id), personality
        )
        development = development_module.normalize(
            self.store.get_development(personality), personality
        )
        anticipations = self.store.list_anticipations(personality)
        future_view = future_module.prospect(anticipations)
        if elapsed_seconds is not None:
            body = body_state_module.advance(
                body, elapsed_seconds, local_hour=local_hour
            )
            self.store.upsert_body_state(body, session_id)
        stored_intentions = self.store.list_intentions(personality)
        due_intentions = intention_module.due(stored_intentions)
        if due_intentions:
            intention_module.mark_notified(due_intentions)
            for row in due_intentions:
                self.store.upsert_intention(row)

        text = payload.get("text")
        scenario = payload.get("scenario")
        if not text and not scenario:
            raise ServiceError("provide either 'text' or 'scenario'")

        identity_match = identity_module.extract(text)
        if identity_match["self_name"]:
            self_model = self_model_module.apply_patch(
                self_model, {"identity": {"name": identity_match["self_name"]}},
                source="stated", confidence=0.95,
            )
            self.store.upsert_self_model(personality, self_model)
        if identity_match["user_name"]:
            user_model = user_model_module.apply_patch(
                user_model, {"name": identity_match["user_name"]},
                source="stated", confidence=0.95,
            )
            person_identity = person_module.apply_patch(
                person_identity, {"canonical_name": identity_match["user_name"]},
                source="stated", confidence=0.95,
            )
            user_model["person_id"] = person_identity["person_id"]
            self.store.upsert_user_model(user_model)
            self.store.upsert_person(person_identity)

        recorded_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds")
        events = []
        for index, raw in enumerate(payload.get("events", [])):
            if not isinstance(raw, dict) or not raw.get("type"):
                continue
            events.append(EventEnvelope(
                type=str(raw["type"]),
                intensity=_clamp_intensity(raw.get("intensity", 1.0)),
                occurred_at=raw.get("occurred_at"),
                recorded_at=raw.get("recorded_at") or recorded_at,
                source=str(raw.get("source") or "api"),
                sequence=int(raw.get("sequence", index)),
                event_id=str(raw.get("event_id") or uuid.uuid4().hex),
                payload=raw.get("payload") if isinstance(raw.get("payload"), dict) else {},
            ))
        repair_text = str(text or "").lower()
        repair_detected = bool(payload.get("repair")) or any(
            marker in repair_text for marker in (
                "对不起", "抱歉", "我错了", "是我不好", "不该", "sorry", "apologize", "原谅我"
            )
        ) or any(event.type == "user_repair" for event in events)
        if repair_detected and not any(event.type == "user_repair" for event in events):
            events.append(EventEnvelope(
                type="user_repair", intensity=1.0, occurred_at=None,
                recorded_at=recorded_at, source="text", sequence=len(events),
                event_id=uuid.uuid4().hex, payload={},
            ))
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

        step_dt = 0.0 if elapsed_seconds is not None else _clamp_dt(payload.get("dt_turns", 1.0))
        objective_elapsed = elapsed_seconds if elapsed_seconds is not None else 0.0
        fallback_relationship = None
        if (
            existing
            and elapsed_seconds is not None
            and not bool(cfg.adaptive_cfg.get("enabled", False))
        ):
            scale = float(cfg.temporal_cfg.get("seconds_per_turn", 60.0))
            fallback_dt = elapsed_seconds / scale if scale > 0 else step_dt
            fallback_relationship = self._decay_relationship(
                existing["state"], cfg, fallback_dt
            )
        decision_turn = 0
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
                    if elapsed_seconds is not None:
                        engine.advance_elapsed(elapsed_seconds)
                consolidation = None
                structmem_result = None
                structmem_summary = None
                if existing:
                    consolidation = self._maybe_consolidate(
                        session_id, engine.turn, cfg, elapsed_seconds
                    )
                if scenario:
                    out = engine.step(StepInput(
                        scenario=str(scenario),
                        turn=engine.turn,
                        events=events,
                        context_summary=str(payload.get("context_summary", "")),
                        tool_available=bool(payload.get("tool_available", True)),
                        dt_turns=step_dt,
                        objective_elapsed_seconds=objective_elapsed,
                        local_hour=local_hour,
                        self_model=self_model,
                        user_id=user_id,
                        user_model=user_model,
                        person_identity=person_identity,
                        body_state=body,
                        development=development,
                        future=future_view,
                        attention=prior_attention,
                        percepts=screen_percepts + observation_percepts,
                        regulation=regulation,
                        emotion_episodes=prior_emotions,
                        repair=repair_detected,
                        intentions=stored_intentions,
                        due_intentions=due_intentions,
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
                        dt_turns=step_dt,
                        objective_elapsed_seconds=objective_elapsed,
                        local_hour=local_hour,
                        self_model=self_model,
                        user_id=user_id,
                        user_model=user_model,
                        person_identity=person_identity,
                        body_state=body,
                        development=development,
                        future=future_view,
                        attention=prior_attention,
                        percepts=screen_percepts + observation_percepts,
                        regulation=regulation,
                        emotion_episodes=prior_emotions,
                        repair=repair_detected,
                        intentions=stored_intentions,
                        due_intentions=due_intentions,
                        feedback=feedback or None,
                    )
                if out.action_cost:
                    body = body_state_module.apply_action_cost(body, out.action_cost)
                    self.store.upsert_body_state(body, session_id)
                regulation_cost = (out.emotion_regulation or {}).get("cost") or {}
                if any(float(regulation_cost.get(k, 0.0)) for k in ("tension", "fatigue")):
                    body = body_state_module.apply_regulation_cost(body, regulation_cost)
                    self.store.upsert_body_state(body, session_id)
                decision_turn = engine.turn
                user_text = str(text or "")
                structmem_result = self._structmem_record(
                    session_id, decision_turn, user_text, payload, cfg, out.behavior,
                )
                structmem_summary = self._maybe_structmem_summarize(
                    session_id, cfg, elapsed_seconds,
                )
                for episode in out.emotion_episodes:
                    if episode.get("memory_id"):
                        continue
                    if float(episode.get("felt_intensity", 0.0)) < 0.15:
                        continue
                    if str(episode.get("name")) not in (
                        "anger", "sadness", "anxiety", "loneliness"
                    ):
                        continue
                    context = str(payload.get("context_summary") or "").strip()
                    text = f"心结：{episode.get('label', episode.get('name'))}。{context or episode.get('cause', '')}"[:260]
                    key = "knot:" + "|".join((
                        personality, user_id, str(episode.get("object", "")),
                        str(episode.get("cause", "")), str(episode.get("name", "")),
                    ))
                    row = self.memory.add(
                        session_id, decision_turn, text, out.behavior,
                        tags=["emotion_knot", str(episode.get("name"))],
                        importance=8.0,
                        affect_tag={"v": -abs(float(episode.get("felt_intensity", 0.0))), "a": 0.12},
                        person_id=(out.person_identity or {}).get("person_id"),
                        kind="emotion_knot",
                        memory_key=key,
                    )
                    if row:
                        episode["memory_id"] = row.get("memory_id")
                        episode["memory_text"] = text
                user_model = user_model_module.apply_emotional_stance(
                    user_model, out.emotion_episodes
                )
                self.store.upsert_user_model(user_model)
                if engine.adaptive is not None:
                    engine.adaptive.states = emotion_module.relationship_tie(
                        out.emotion_episodes, engine.adaptive.states,
                        cfg.raw.get("emotion", {}).get("relationship_tie", {}),
                    )
                state = engine.export_state()
                state["attention"] = list(out.attention)
                state["emotion_episodes"] = list(out.emotion_episodes)
                self.store.replace_emotion_objects(
                    personality, user_id, list(out.emotion_episodes)
                )
                if fallback_relationship is not None:
                    state["relationship"] = fallback_relationship
                elif existing and existing["state"].get("relationship"):
                    state["relationship"] = existing["state"]["relationship"]
            finally:
                engine.close()

        self.store.upsert(session_id, personality, state)
        structmem_rows = self._structmem_prompt_rows(session_id, str(user_text or ""), cfg)
        if structmem_rows:
            out = replace(out, memories=list(out.memories) + structmem_rows)
        result = out.as_dict()
        result.update({
            "consolidation": consolidation,
            "structmem": {
                "event": {
                    "event_id": structmem_result.get("event_id"),
                    "counts": structmem_result.get("counts") or {},
                    "entries": len(structmem_result.get("entries") or []),
                    "reason": structmem_result.get("reason"),
                } if structmem_result else None,
                "summary": structmem_summary,
            } if structmem_result or structmem_summary else None,
            "session_id": session_id,
            "personality": personality,
            "observations": observations,
            "perception_loop": (self.observation_client.status()
                                if self.observation_client is not None else {"enabled": False}),
            "route": result.pop("scenario_meta", {}),
            "config_digest": cfg.digest,
            "elapsed_seconds": elapsed_seconds,
            "local_hour": local_hour,
            "body_state": body,
            "user_stance": user_model.get("emotional_stance"),
            "safety": safety.assess(str(payload.get("text") or "")),
            "multimodal": multimodal_view,
        })
        result["behavior_label"] = cfg.raw["behaviors"]["definitions"][out.behavior].get("label", out.behavior)
        view_depth = str(cfg.memory_cfg.get("view_depth") or "L2")
        result["directive"] = render_directive(
            out, cfg, str(payload.get("context_summary", "")), out.memories,
            memory_depth=view_depth,
        )
        result["chat_directive"] = render_chat_anchor(
            out, cfg, str(payload.get("context_summary", "")), out.memories,
            memory_depth=view_depth,
        )
        safety_view = result.get("safety") or {}
        clinical = {"text": "", "injected": False, "sources": []}
        if not safety_view.get("requires_human"):
            clinical = self._clinical_context(
                personality, session_id, str(payload.get("text") or ""),
            )
        multimodal_summary = str(multimodal_view.get("summary") or "")
        if multimodal_summary and not safety_view.get("requires_human"):
            result["directive"] = result["directive"].rstrip() + "\n\n" + multimodal_summary
            result["chat_directive"] = result["chat_directive"].rstrip() + "\n\n" + multimodal_summary
        if clinical.get("text"):
            result["directive"] = result["directive"].rstrip() + "\n\n" + clinical["text"]
            result["chat_directive"] = result["chat_directive"].rstrip() + "\n\n" + clinical["text"]
        result["clinical"] = {
            "summary": clinical.get("text", ""),
            "injected": bool(clinical.get("injected")),
            "sources": list(clinical.get("sources") or []),
            "assumption_not_diagnosis": True,
        }
        return result

    @staticmethod
    def _clip(value: Any, limit: int = 80) -> str:
        text = " ".join(str(value or "").split())
        return text[:limit]

    def _clinical_context(self, personality: str, session_id: str,
                          user_text: str = "") -> Dict[str, Any]:
        cfg = self.config(personality)
        return clinical_context_module.build(
            self.formulation.latest(personality, session_id),
            self.schema_memory.latest(personality, session_id),
            self.session_memory.latest(personality, session_id),
            self.alliance.latest(personality, session_id),
            query=user_text,
            cfg=dict(cfg.raw.get("clinical") or {}),
        )

    def _decay_relationship(self, state: Dict[str, Any], cfg: Config, dt: float) -> Dict[str, float]:
        """Slow fallback drift used when the adaptive layer is disabled."""
        raw = state.get("relationship") or {}
        out: Dict[str, float] = {}
        for name, spec in (cfg.adaptive_cfg.get("states") or {}).items():
            value = float(raw.get(name, spec.get("init", 0.5)))
            setpoint = float(spec.get("setpoint", spec.get("init", 0.5)))
            half = float(spec.get("half_life", 8.0))
            factor = 1.0 - 0.5 ** (max(0.0, dt) / half) if half > 0 else 1.0
            value += factor * (setpoint - value)
            lo, hi = (spec.get("bounds") or [0.0, 1.0])[:2]
            out[name] = round(max(float(lo), min(float(hi), value)), 6)
        return out

    def _structmem(self, cfg: Config) -> Optional[StructMem]:
        block = dict(cfg.memory_cfg.get("structmem") or {})
        if not block.get("enabled", False):
            return None
        tiers = dict(cfg.memory_cfg.get("tiers") or {})
        embedding_cfg = dict(cfg.memory_cfg.get("embedding") or {})
        return StructMem(
            self.memory,
            extractor=heuristic_extract,
            summarizer=heuristic_summarizer,
            summary_window_seconds=float(block.get("summary_window_seconds", 3600)),
            max_events_per_window=int(block.get("max_events_per_window", 20)),
            top_k_seeds=int(block.get("top_k_seeds", 8)),
            summary_k=int(block.get("summary_k", 3)),
            min_events=int(block.get("min_events", 2)),
            max_summary_chars=int(block.get("max_summary_chars", 320)),
            default_tier=(str(tiers.get("default", "stm")) if tiers.get("enabled", False) else None),
            stm_ttl_seconds=float(tiers.get("stm_ttl_seconds", 259200)),
            embedding_cfg=embedding_cfg,
            candidate_mode=bool(block.get("candidate_mode", False)),
        )

    def _structmem_record(self, session_id: str, turn: int, text: str,
                          payload: Dict[str, Any], cfg: Config,
                          behavior: str) -> Optional[Dict[str, Any]]:
        struct = self._structmem(cfg)
        if struct is None or not str(text or "").strip():
            return None
        result = struct.record(
            session_id,
            turn,
            str(text),
            behavior=behavior,
            occurred_at=payload.get("occurred_at"),
            source_message_id=payload.get("message_id") or payload.get("source_message_id"),
            person_id=(payload.get("person_identity") or {}).get("person_id")
            if isinstance(payload.get("person_identity"), dict) else None,
        )
        tiers = dict(cfg.memory_cfg.get("tiers") or {})
        if tiers.get("enabled", False):
            tier_result = self.memory.tier_maintenance(session_id, tiers)
            archived = tier_result.get("archived_event_ids") or []
            if archived:
                struct.invalidate_summaries(session_id, archived, "stm_expired")
        conflicts = dict(cfg.memory_cfg.get("conflicts") or {})
        if conflicts.get("enabled", False):
            new_ids = [str(row.get("memory_id")) for row in result.get("entries") or []] if isinstance(result, dict) else []
            conflict_result = self.memory.resolve_conflicts(session_id, conflicts, new_ids)
            superseded_ids = conflict_result.get("ids") or []
            if superseded_ids:
                event_ids = []
                with self.memory._lock:
                    self.memory._ensure_loaded()
                    for row in self.memory._cache.get(session_id, []):
                        if str(row.get("memory_id")) in set(superseded_ids) and row.get("event_id"):
                            event_ids.append(str(row["event_id"]))
                if event_ids:
                    struct.invalidate_summaries(session_id, event_ids, "superseded")
        return result

    def _maybe_structmem_summarize(self, session_id: str, cfg: Config,
                                   elapsed_seconds: Optional[float]) -> Optional[Dict[str, Any]]:
        struct = self._structmem(cfg)
        if struct is None or elapsed_seconds is None:
            return None
        block = dict(cfg.memory_cfg.get("structmem") or {})
        gap = float(block.get("summary_gap_seconds", 3600))
        if elapsed_seconds < gap:
            return None
        result = struct.summarize_all(session_id)
        return result if result.get("created") else None

    def _structmem_prompt_rows(self, session_id: str, query: str,
                               cfg: Config) -> List[Dict[str, Any]]:
        struct = self._structmem(cfg)
        if struct is None or not query:
            return []
        rows = struct.summary_store.search(
            session_id, query, limit=max(0, struct.summary_k),
        )
        return [
            {
                "turn": row.get("turn", (row.get("time_range") or {}).get("end", "?")),
                "text": str(row.get("text", "")),
                "kind": "structmem_summary",
                "summary_id": row.get("summary_id"),
            }
            for row in rows
            if str(row.get("text", "")).strip()
        ]

    def _maybe_consolidate(self, session_id: str, turn: int, cfg: Config,
                           elapsed_seconds: Optional[float]) -> Optional[Dict[str, Any]]:
        block = cfg.memory_cfg.get("consolidation", {})
        if not block.get("enabled", False) or elapsed_seconds is None:
            return None
        gap = float(block.get("gap_seconds", 21600.0))
        if elapsed_seconds < gap:
            return None
        result = self.memory.consolidate(session_id, turn, cfg=block)
        return result if result.get("created") else None

    def affect_tick(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Advance the fast affect layer without making a behavioural decision."""
        session_id = str(payload.get("session_id") or "")
        if not session_id:
            raise ServiceError("affect tick requires session_id")
        self._check_rate(session_id)
        existing = self.store.get(session_id)
        requested = payload.get("personality")
        if existing and requested and requested != existing["personality"]:
            raise ServiceError(
                f"session {session_id!r} is bound to {existing['personality']!r}, got {requested!r}", 409
            )
        personality = existing["personality"] if existing else (requested or DEFAULT_PERSONALITY)
        cfg = self.config(personality)
        local_hour = _local_hour(payload.get("local_hour"))
        elapsed_seconds = _elapsed_since(existing, payload)
        if elapsed_seconds is None:
            dt = _clamp_dt(payload.get("dt_turns", 1.0))
        else:
            elapsed_seconds = min(
                elapsed_seconds,
                float(cfg.temporal_cfg.get("max_gap_seconds", 259200.0)),
            )
            scale = float(cfg.temporal_cfg.get("seconds_per_turn", 60.0))
            dt = max(0.0, elapsed_seconds / scale) if scale > 0 else _clamp_dt(payload.get("dt_turns", 1.0))
        with self._lock(session_id):
            engine = PersonalityEngine(
                cfg,
                backend="table",
                seed=payload.get("seed"),
                audit_path=self.audit_path,
                run_id=session_id,
                memory=self.memory,
            )
            try:
                if existing:
                    engine.restore_state(existing["state"])
                advance_seconds = (
                    elapsed_seconds
                    if elapsed_seconds is not None
                    else dt * float(cfg.temporal_cfg.get("seconds_per_turn", 60.0))
                )
                engine.advance_elapsed(advance_seconds, local_hour=local_hour)
                body = body_state_module.normalize(
                    self.store.get_body_state(personality, session_id), personality
                )
                body = body_state_module.advance(
                    body, advance_seconds, local_hour=local_hour
                )
                self.store.upsert_body_state(body, session_id)
                state = engine.export_state()
                label = engine.affect_model.describe(engine.affect_state)
                style = engine.affect_model.style_modifiers(engine.affect_state)
                affect = engine.affect_state.as_dict()
                if engine.adaptive is not None:
                    relationship = dict(engine.adaptive.states)
                    mode = engine.adaptive.mode
                else:
                    relationship = self._decay_relationship(existing["state"] if existing else {}, cfg, dt)
                    state["relationship"] = relationship
                    mode = "normal"
            finally:
                engine.close()
        self.store.upsert(session_id, personality, state)
        return {
            "session_id": session_id,
            "personality": personality,
            "turn": state.get("turn", 0),
            "affect": affect,
            "label": label,
            "style": style,
            "relationship": relationship,
            "mode": mode,
            "elapsed_seconds": elapsed_seconds,
        }

    # -- plugin manifests ------------------------------------------------
    def plugins_list(self) -> Dict[str, Any]:
        return {"plugins": self.plugin_host.manifests(), "host": self.plugin_host.status()}

    # -- explicit screen perception --------------------------------------
    def perception_get(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(payload.get("session_id") or "")
        if not session_id:
            raise ServiceError("perception get requires session_id")
        rows = perception_module.active(self.store.get_screen_percepts(session_id))
        return {"session_id": session_id, "percepts": rows,
                "summary": perception_module.summary(rows)}

    def perception_update(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(payload.get("session_id") or "")
        if not session_id:
            raise ServiceError("perception update requires session_id")
        action = str(payload.get("action") or "observe")
        if action == "clear":
            self.store.clear_screen_percepts(session_id)
            return {"ok": True, "session_id": session_id, "percepts": []}
        if action != "observe":
            raise ServiceError("unknown perception action")
        raw = payload.get("observation")
        if not isinstance(raw, dict):
            raw = payload
        try:
            item = perception_module.normalize(raw)
        except ValueError as exc:
            raise ServiceError(str(exc), 400) from exc
        if item is None:
            raise ServiceError("empty screen observation", 400)
        rows = self.store.get_screen_percepts(session_id)
        rows.append(item)
        rows = perception_module.active(rows)
        self.store.upsert_screen_percepts(session_id, rows)
        return {"ok": True, "session_id": session_id, "percept": item,
                "percepts": rows, "summary": perception_module.summary(rows)}

    # -- future / anticipation ------------------------------------------
    def future_get(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        rows = self.store.list_anticipations(personality)
        return {"personality": personality, "anticipations": rows,
                "prospect": future_module.prospect(rows)}

    def future_update(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        action = str(payload.get("action") or "add")
        if action == "add":
            text = str(payload.get("text") or "")
            if not text.strip():
                raise ServiceError("future add requires text")
            row = future_module.new(
                personality, text,
                at=payload.get("at"),
                valence=_clamp_number(payload.get("valence", 0.0), -1.0, 1.0, 0.0),
                likelihood=_clamp_number(payload.get("likelihood", 0.6), 0.0, 1.0, 0.6),
                source=str(payload.get("source") or "user"),
                confidence=_clamp_number(payload.get("confidence", 0.7), 0.0, 1.0, 0.7),
            )
        elif action in ("complete", "cancel"):
            anticipation_id = str(payload.get("id") or "")
            row = self.store.get_anticipation(anticipation_id)
            if row is None or row.get("personality") != personality:
                raise ServiceError("anticipation not found", 404)
            row["status"] = "done" if action == "complete" else "cancelled"
            row["updated_at"] = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        else:
            raise ServiceError("unknown future action")
        self.store.upsert_anticipation(row)
        record = {
            "timestamp": datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds"),
            "personality": personality,
            "action": action,
            "anticipation": row,
        }
        try:
            self.future_audit_path.parent.mkdir(parents=True, exist_ok=True)
            with self.future_audit_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass
        return {"ok": True, "personality": personality, "anticipation": row}

    # -- long-term emotion objects ---------------------------------------
    def emotion_objects_get(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        user_id = str(payload.get("user_id") or "default")
        rows = self.store.list_emotion_objects(personality, user_id)
        return {"personality": personality, "user_id": user_id,
                "emotions": rows,
                "summary": emotion_module.persistent_summary(rows)}

    # -- learning / development -----------------------------------------
    def development_get(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        state = development_module.normalize(
            self.store.get_development(personality), personality
        )
        return {"personality": personality, "development": state,
                "summary": development_module.summary(state)}

    def development_update(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        current = development_module.normalize(
            self.store.get_development(personality), personality
        )
        action = str(payload.get("action") or "practice")
        if action == "practice":
            skill = str(payload.get("skill") or "")
            if not skill.strip():
                raise ServiceError("practice requires skill")
            state = development_module.practice(
                current, skill, bool(payload.get("success", True)),
                source=str(payload.get("source") or "practice"),
            )
        elif action == "life_event":
            text = str(payload.get("text") or "")
            if not text.strip():
                raise ServiceError("life_event requires text")
            state = development_module.life_event(
                current, text,
                kind=str(payload.get("kind") or "event"),
                impact=_clamp_number(payload.get("impact", 0.0), -1.0, 1.0, 0.0),
                source=str(payload.get("source") or "event"),
            )
        else:
            raise ServiceError("unknown development action")
        self.store.upsert_development(state)
        record = {
            "timestamp": datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds"),
            "personality": personality,
            "action": action,
            "payload": payload,
            "digest": development_module.digest(state),
        }
        try:
            self.development_audit_path.parent.mkdir(parents=True, exist_ok=True)
            with self.development_audit_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass
        return {"ok": True, "personality": personality,
                "development": state, "summary": development_module.summary(state)}

    # -- body / interoception -------------------------------------------
    def body_get(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        session_id = str(payload.get("session_id") or "")[:128]
        self.config(personality)
        state = body_state_module.normalize(
            self.store.get_body_state(personality, session_id), personality
        )
        return {"personality": personality, "body_state": state,
                "summary": body_state_module.summary(state)}

    def body_update(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        session_id = str(payload.get("session_id") or "")[:128]
        self.config(personality)
        current = body_state_module.normalize(
            self.store.get_body_state(personality, session_id), personality
        )
        action = str(payload.get("action") or "update")
        if action == "sleep":
            state = body_state_module.set_sleep(current, True)
        elif action == "wake":
            state = body_state_module.set_sleep(current, False)
        elif action == "update":
            patch = payload.get("patch")
            if not isinstance(patch, dict) or not patch:
                raise ServiceError("body update requires a non-empty 'patch' object")
            state = body_state_module.apply_patch(current, patch)
        else:
            raise ServiceError("unknown body action")
        self.store.upsert_body_state(state, session_id)
        if action == "sleep":
            shy = self.config(personality).memory_cfg.get("shy", {})
            if shy.get("enabled", False):
                try:
                    self.memory.sleep(
                        decay=float(shy.get("decay", 0.97)),
                        min_offset=float(shy.get("min_offset", -10.0)),
                    )
                except Exception:
                    pass
        tiers = dict(self.config(personality).memory_cfg.get("tiers") or {})
        if tiers.get("enabled", False):
            try:
                tier_result = self.memory.tier_maintenance(session_id, tiers)
                archived = tier_result.get("archived_event_ids") or []
                if archived:
                    struct = self._structmem(self.config(personality))
                    if struct is not None:
                        struct.invalidate_summaries(session_id, archived, "stm_expired")
            except Exception:
                pass
        record = {
            "timestamp": datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds"),
            "personality": personality,
            "session_id": session_id,
            "action": action,
            "body_state": state,
        }
        try:
            self.body_audit_path.parent.mkdir(parents=True, exist_ok=True)
            with self.body_audit_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass
        return {"ok": True, "personality": personality, "session_id": session_id,
                "body_state": state, "summary": body_state_module.summary(state)}

    # -- person identity -------------------------------------------------
    def person_get(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        person_id = str(payload.get("person_id") or "").strip()
        if person_id:
            model = person_module.normalize(self.store.get_person(person_id), person_id)
            return {"person": model, "summary": person_module.summary(model)}
        face = str(payload.get("face") or "").strip() or None
        voice = str(payload.get("voice") or "").strip() or None
        people = [person_module.normalize(row, str(row.get("person_id") or ""))
                  for row in self.store.list_people()]
        if face or voice:
            match = person_module.resolve(people, face=face, voice=voice)
            return {"person": match,
                    "summary": person_module.summary(match) if match else ""}
        return {"people": people, "count": len(people)}

    def person_update(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        person_id = str(payload.get("person_id") or "").strip()
        if not person_id:
            raise ServiceError("person update requires person_id", 400)
        current = person_module.normalize(self.store.get_person(person_id), person_id)
        patch = {key: payload[key] for key in
                 ("canonical_name", "name", "aliases", "relationship", "identifiers")
                 if key in payload}
        if payload.get("consent") is not None:
            current["consent"] = str(payload["consent"])[:32]
        model = person_module.apply_patch(
            current, patch,
            source=str(payload.get("source") or "stated"),
            confidence=float(payload.get("confidence", 0.9) or 0.9),
        )
        self.store.upsert_person(model)
        return {"ok": True, "person": model, "summary": person_module.summary(model)}

    # -- per-person social state -----------------------------------------
    def social_get(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        person_id = str(payload.get("person_id") or "").strip()
        cfg = self.config(personality)
        social_cfg = cfg.raw.get("social", {}) or {}
        if not person_id:
            rows = [social_module.from_dict(row, str(row.get("person_id") or ""))
                    for row in self.store.list_social(personality)]
            return {"enabled": bool(social_cfg.get("enabled", False)),
                    "people": [social_module.summary(row) for row in rows],
                    "count": len(rows)}
        state = social_module.from_dict(
            self.store.get_social(personality, person_id), person_id,
        )
        return {
            "enabled": bool(social_cfg.get("enabled", False)),
            "state": state.as_dict(),
            "summary": social_module.summary(state),
        }

    def social_update(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        person_id = str(payload.get("person_id") or "").strip()
        if not person_id:
            raise ServiceError("social update requires person_id", 400)
        cfg = self.config(personality)
        social_cfg = cfg.raw.get("social", {}) or {}
        if not social_cfg.get("enabled", False):
            return {"ok": False, "reason": "social_disabled"}
        action = str(payload.get("action") or "observe")
        state = social_module.from_dict(
            self.store.get_social(personality, person_id), person_id,
        )
        if action == "observe":
            if "satisfaction" not in payload:
                raise ServiceError("observe requires satisfaction", 400)
            state = social_module.observe(
                state,
                satisfaction=float(payload.get("satisfaction", 0.5)),
                weight=float(payload.get("weight", social_cfg.get("trust_weight", 0.25))),
                warmth_gain=float(social_cfg.get("warmth_gain", 0.02)),
            )
        elif action == "set_warmth":
            state = social_module.with_warmth(state, float(payload.get("warmth", 0.0)))
        else:
            raise ServiceError("social action must be observe or set_warmth", 400)
        self.store.upsert_social(personality, state.as_dict())
        return {"ok": True, "state": state.as_dict(),
                "summary": social_module.summary(state)}

    # -- user model / ToM ------------------------------------------------
    def user_get(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        user_id = str(payload.get("user_id") or "default")[:64]
        if not re.fullmatch(r"[A-Za-z0-9_.:@-]{1,64}", user_id):
            raise ServiceError("invalid user_id", 400)
        model = user_model_module.normalize(
            self.store.get_user_model(personality, user_id), personality, user_id
        )
        return {"personality": personality, "user_id": user_id,
                "user_model": model, "summary": user_model_module.summary(model)}

    def user_update(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        user_id = str(payload.get("user_id") or "default")[:64]
        if not re.fullmatch(r"[A-Za-z0-9_.:@-]{1,64}", user_id):
            raise ServiceError("invalid user_id", 400)
        patch = payload.get("patch")
        if not isinstance(patch, dict) or not patch:
            raise ServiceError("user update requires a non-empty 'patch' object")
        source = str(payload.get("source") or "stated")[:40]
        confidence = _clamp_number(payload.get("confidence", 0.8), 0.0, 1.0, 0.8)
        current = user_model_module.normalize(
            self.store.get_user_model(personality, user_id), personality, user_id
        )
        model = user_model_module.apply_patch(
            current, patch, source=source, confidence=confidence
        )
        self.store.upsert_user_model(model)
        record = {
            "timestamp": datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds"),
            "personality": personality,
            "user_id": user_id,
            "source": source,
            "confidence": confidence,
            "patch": patch,
            "digest": user_model_module.digest(model),
        }
        try:
            self.user_model_audit_path.parent.mkdir(parents=True, exist_ok=True)
            with self.user_model_audit_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass
        return {"ok": True, "personality": personality, "user_id": user_id,
                "user_model": model, "summary": user_model_module.summary(model)}

    # -- intentions ------------------------------------------------------
    def intention_list(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        rows = self.store.list_intentions(personality)
        status = payload.get("status")
        if status in intention_module.STATUSES:
            rows = [row for row in rows if row.get("status") == status]
        return {
            "personality": personality,
            "intentions": rows,
            "due": intention_module.due(rows),
        }

    def intention_update(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        action = str(payload.get("action") or "create")
        if action == "create":
            text = str(payload.get("text") or "")
            if not text.strip():
                raise ServiceError("intention create requires text")
            row = intention_module.new(
                personality, text,
                due_at=payload.get("due_at"),
                source=str(payload.get("source") or "user"),
                confidence=_clamp_number(payload.get("confidence", 0.8), 0.0, 1.0, 0.8),
                priority=int(payload.get("priority", 3)),
            )
        elif action in ("update", "complete", "cancel"):
            intention_id = str(payload.get("id") or "")
            row = self.store.get_intention(intention_id)
            if row is None or row.get("personality") != personality:
                raise ServiceError("intention not found", 404)
            if action == "update":
                for key in ("text", "due_at", "priority", "status"):
                    if key in payload:
                        row[key] = payload[key]
            else:
                row = intention_module.complete(
                    row, status="done" if action == "complete" else "cancelled"
                )
            row = intention_module.normalize(row, personality)
            if row is None:
                raise ServiceError("invalid intention")
        else:
            raise ServiceError("unknown intention action")
        self.store.upsert_intention(row)
        record = {
            "timestamp": datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds"),
            "personality": personality,
            "action": action,
            "intention": row,
        }
        try:
            self.intention_audit_path.parent.mkdir(parents=True, exist_ok=True)
            with self.intention_audit_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass
        return {"ok": True, "personality": personality, "intention": row}

    # -- self model ------------------------------------------------------
    def self_get(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        cfg = self.config(personality)
        model = self_model_module.normalize(
            self.store.get_self_model(personality), personality, cfg.display_name
        )
        return {
            "personality": personality,
            "self_model": model,
            "summary": self_model_module.summary(model),
        }

    def self_update(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        cfg = self.config(personality)
        patch = payload.get("patch")
        if not isinstance(patch, dict) or not patch:
            raise ServiceError("self update requires a non-empty 'patch' object")
        source = str(payload.get("source") or "user")[:80]
        confidence = _clamp_number(payload.get("confidence", 0.8), 0.0, 1.0, 0.8)
        current = self_model_module.normalize(
            self.store.get_self_model(personality), personality, cfg.display_name
        )
        model = self_model_module.apply_patch(
            current, patch, source=source, confidence=confidence
        )
        self.store.upsert_self_model(personality, model)
        record = {
            "timestamp": datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds"),
            "personality": personality,
            "source": source,
            "confidence": confidence,
            "patch": patch,
            "digest": self_model_module.digest(model),
        }
        try:
            self.self_model_audit_path.parent.mkdir(parents=True, exist_ok=True)
            with self.self_model_audit_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass
        return {
            "ok": True,
            "personality": personality,
            "self_model": model,
            "summary": self_model_module.summary(model),
        }

    # -- memory broker ---------------------------------------------------
    def schema_get(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        session_id = str(payload.get("session_id") or "")
        return {
            "personality": personality,
            "session_id": session_id,
            "schema_memory": self.schema_memory.latest(personality, session_id),
            "history": self.schema_memory.history(personality, session_id),
            "not_a_diagnosis": True,
        }

    def schema_update(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        session_id = str(payload.get("session_id") or "")
        patch = payload.get("patch")
        if not isinstance(patch, dict) or not patch:
            raise ServiceError("schema update requires a non-empty 'patch' object")
        try:
            return self.schema_memory.update(
                personality, session_id, patch,
                source=str(payload.get("source") or "user"),
            )
        except (TypeError, ValueError) as exc:
            raise ServiceError(str(exc)) from exc

    def session_get(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        session_id = str(payload.get("session_id") or "")
        return {
            "personality": personality,
            "session_id": session_id,
            "session_memory": self.session_memory.latest(personality, session_id),
            "history": self.session_memory.history(personality, session_id),
            "not_a_diagnosis": True,
        }

    def session_update(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        session_id = str(payload.get("session_id") or "")
        patch = payload.get("patch")
        if not isinstance(patch, dict) or not patch:
            raise ServiceError("session update requires a non-empty 'patch' object")
        try:
            return self.session_memory.update(
                personality, session_id, patch,
                source=str(payload.get("source") or "user"),
            )
        except (TypeError, ValueError) as exc:
            raise ServiceError(str(exc)) from exc

    def session_close(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        session_id = str(payload.get("session_id") or "")
        try:
            return self.session_memory.close(
                personality, session_id,
                str(payload.get("capsule") or ""),
                next_steps=payload.get("next_steps") if isinstance(payload.get("next_steps"), list) else None,
            )
        except (TypeError, ValueError) as exc:
            raise ServiceError(str(exc)) from exc

    def alliance_get(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        session_id = str(payload.get("session_id") or "")
        return {
            "personality": personality,
            "session_id": session_id,
            "alliance": self.alliance.latest(personality, session_id),
            "history": self.alliance.history(personality, session_id),
            "not_a_diagnosis": True,
        }

    def alliance_update(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        session_id = str(payload.get("session_id") or "")
        patch = payload.get("patch")
        if not isinstance(patch, dict) or not patch:
            raise ServiceError("alliance update requires a non-empty 'patch' object")
        try:
            return self.alliance.update(
                personality, session_id, patch,
                source=str(payload.get("source") or "user"),
            )
        except (TypeError, ValueError) as exc:
            raise ServiceError(str(exc)) from exc

    def alliance_event(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        session_id = str(payload.get("session_id") or "")
        try:
            return self.alliance.event(
                personality, session_id,
                str(payload.get("action") or ""),
                note=str(payload.get("note") or ""),
                rupture_id=str(payload.get("rupture_id") or ""),
            )
        except (TypeError, ValueError) as exc:
            raise ServiceError(str(exc)) from exc

    def safety_assess(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return safety.assess(str(payload.get("text") or ""))

    def safety_plan_get(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        session_id = str(payload.get("session_id") or "")
        return {
            "personality": personality,
            "session_id": session_id,
            "plan": self.safety_plan.latest(personality, session_id),
            "history": self.safety_plan.history(personality, session_id),
            "user_owned": True,
            "not_a_diagnosis": True,
        }

    def safety_plan_update(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        session_id = str(payload.get("session_id") or "")
        patch = payload.get("patch")
        if not isinstance(patch, dict) or not patch:
            raise ServiceError("safety plan update requires a non-empty 'patch' object")
        try:
            row = self.safety_plan.update(personality, session_id, patch)
        except (TypeError, ValueError) as exc:
            raise ServiceError(str(exc)) from exc
        return row

    def web_search(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        query = str(payload.get("query") or "").strip()
        if not query:
            raise ServiceError("web search requires 'query'")
        provider = str(payload.get("provider") or "brave").lower()
        count = max(1, min(10, int(payload.get("count", 5))))
        key_env = str(payload.get("api_key_env") or web_search_worker.PROVIDERS.get(provider, {}).get("key_env", ""))
        key = os.environ.get(key_env, "") if key_env else ""
        if not key:
            key_file = Path(
                payload.get("api_key_file")
                or os.environ.get("WEB_SEARCH_KEY_FILE")
                or Path.home() / ".dsh" / "chubbyfish" / "search.key"
            ).expanduser()
            try:
                raw = key_file.read_text(encoding="utf-8").strip()
                if raw.startswith("{"):
                    data = json.loads(raw)
                    key = str(data.get(provider) or data.get("api_key") or "")
                else:
                    key = raw
            except (OSError, ValueError):
                key = ""
        if not key:
            raise ServiceError(f"{key_env or provider} is not set", 503)
        try:
            rows = web_search_worker.search(provider, query, key, count)
        except (TypeError, ValueError) as exc:
            raise ServiceError(str(exc)) from exc
        observation = network_observation.build(
            "search", {"query": query, "provider": provider, "results": rows},
            confidence=0.55,
        )
        return {
            "ok": True,
            "query": query,
            "provider": provider,
            "count": len(rows),
            "observation": observation,
        }

    def perception_sensory(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        observation = payload.get("observation") if isinstance(payload.get("observation"), dict) else payload
        rows = observations_from_sensory(observation)
        result = multimodal_module.fuse(rows)
        result["sensory_observations"] = len(rows)
        return result

    def perception_fuse(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        observations = payload.get("observations")
        if not isinstance(observations, list):
            raise ServiceError("perception fuse requires an 'observations' list")
        try:
            return multimodal_module.fuse(observations)
        except (TypeError, ValueError) as exc:
            raise ServiceError(str(exc)) from exc

    def formulation_get(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        session_id = str(payload.get("session_id") or "")
        return {
            "personality": personality,
            "session_id": session_id,
            "formulation": self.formulation.latest(personality, session_id),
            "history": self.formulation.history(personality, session_id),
            "not_a_diagnosis": True,
        }

    def formulation_update(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        personality = str(payload.get("personality") or DEFAULT_PERSONALITY)
        self.config(personality)
        session_id = str(payload.get("session_id") or "")
        patch = payload.get("patch")
        if not isinstance(patch, dict) or not patch:
            raise ServiceError("formulation update requires a non-empty 'patch' object")
        try:
            row = self.formulation.update(
                personality, session_id, patch,
                source=str(payload.get("source") or "user"),
                confidence=float(payload.get("confidence", 0.8)),
            )
        except (TypeError, ValueError) as exc:
            raise ServiceError(str(exc)) from exc
        try:
            self.audit_path.parent.mkdir(parents=True, exist_ok=True)
            with self.audit_path.with_name("formulation_audit.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({
                    "timestamp": datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds"),
                    "action": "update",
                    "formulation": row,
                }, ensure_ascii=False) + "\n")
        except OSError:
            pass
        return row

    def memory_search(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(payload.get("session_id") or "")
        text = str(payload.get("text") or payload.get("query") or "")
        if not session_id or not text:
            raise ServiceError("memory search requires session_id and text")
        self._check_rate(session_id)
        limit = max(1, min(100, int(payload.get("k", 20))))
        rows = self.memory.search(session_id, text, k=limit)
        return {
            "session_id": session_id,
            "query": text,
            "count": len(rows),
            "memories": rows,
            "method": "fts5_token_hashes",
        }

    def memory_recall(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(payload.get("session_id") or "")
        text = str(payload.get("text") or "")
        if not session_id or not text:
            raise ServiceError("memory recall requires session_id and text")
        self._check_rate(session_id)
        existing = self.store.get(session_id)
        personality = (existing["personality"] if existing else payload.get("personality")) or DEFAULT_PERSONALITY
        cfg = self.config(personality)
        block = cfg.memory_cfg
        activation = dict(block.get("activation", {}))
        activation["spread"] = block.get("spread", {})
        activation["tiers"] = block.get("tiers", {})
        activation["consolidation"] = block.get("consolidation", {})
        turn = int(payload.get("turn", self.memory.max_turn(session_id) + 1))
        limit = max(1, min(20, int(payload.get("k", 5))))
        if activation.get("enabled", False):
            tiers = dict(activation.get("tiers") or {})
            if tiers.get("enabled", False) and tiers.get("quota"):
                rows = self.memory.recall_tiered(
                    session_id, text, turn, k=limit, activation_cfg=activation
                )
            else:
                rows = self.memory.recall_activated(
                    session_id, text, turn, k=limit, activation_cfg=activation
                )
        else:
            rows = self.memory.recall(session_id, text, k=limit, current_turn=turn)
        return {
            "session_id": session_id,
            "personality": personality,
            "turn": turn,
            "count": len(rows),
            "memories": rows,
        }

    def memory_admit(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(payload.get("session_id") or "")
        text = str(payload.get("text") or "")
        if not session_id or not text:
            raise ServiceError("memory admit requires session_id and text")
        self._check_rate(session_id)
        existing = self.store.get(session_id)
        requested = payload.get("personality")
        if existing and requested and requested != existing["personality"]:
            raise ServiceError(
                f"session {session_id!r} is bound to {existing['personality']!r}, got {requested!r}", 409
            )
        personality = existing["personality"] if existing else (requested or DEFAULT_PERSONALITY)
        cfg = self.config(personality)
        turn = int(payload.get("turn", self.memory.max_turn(session_id) + 1))
        affect = payload.get("affect") if isinstance(payload.get("affect"), dict) else {}
        if affect:
            intensity = max(abs(float(affect.get("valence", 0.0))), abs(float(affect.get("arousal", 0.0))))
            intensity = max(0.0, min(1.0, intensity))
        else:
            intensity = _clamp_number(payload.get("affect_intensity", 0.0), 0.0, 1.0, 0.0)
        scenario = str(payload.get("scenario") or "casual_chat")
        memory_key = str(payload.get("memory_key") or "") or None
        existing_key = self.memory.find_by_key(session_id, memory_key) if memory_key else None
        if existing_key is not None:
            if existing_key.get("text") == text:
                self.memory.reinforce(session_id, existing_key, turn)
                return {
                    "decision": "STORE",
                    "stored": False,
                    "duplicate_of": existing_key.get("turn"),
                    "memory_id": existing_key.get("memory_id"),
                    "memory_key": memory_key,
                }
            return {
                "decision": "CONFLICT",
                "stored": False,
                "memory_id": existing_key.get("memory_id"),
                "memory_key": memory_key,
                "reason": "existing key has different text",
            }
        force = bool(payload.get("force"))
        if force:
            record = {
                "decision": "STORE",
                "forced": True,
                "forced_reason": str(payload.get("force_reason") or "migration"),
                "salience": 1.0,
                "probability": 1.0,
                "roll": None,
                "evidence": {},
            }
            decision = {
                "eligible": True,
                "store": True,
                "admission": record,
                "duplicate": None,
                "evidence": {},
            }
        else:
            decision = admission.evaluate(
                self.memory, session_id, text, scenario, intensity, cfg, self._memory_rng()
            )
            record = decision["admission"]
        if not decision["eligible"]:
            return {"decision": "SKIP", "reason": "not_memorable", "stored": False}
        if not decision["store"]:
            return {
                "decision": "SKIP",
                "stored": False,
                "admission": record,
                "evidence": decision["evidence"],
            }
        duplicate = decision["duplicate"]
        if duplicate is not None:
            self.memory.reinforce(session_id, duplicate, turn)
            return {
                "decision": "STORE",
                "stored": False,
                "duplicate_of": duplicate.get("turn"),
                "admission": record,
                "evidence": decision["evidence"],
            }
        importance = max(
            memory_importance(text),
            float(payload.get("importance", 0.0) or 0.0),
        )
        if record is not None:
            record["source"] = str(payload.get("source") or "memory_admit")
            importance = max(importance, 1.0 + 9.0 * float(record.get("salience", 0.0)))
        row = self.memory.add(
            session_id, turn, text,
            str(payload.get("behavior") or "deliberate"),
            tags=["manual"] if not payload.get("tags") else list(payload.get("tags") or []),
            importance=importance,
            admission=record,
            memory_key=memory_key,
            source_kind=str(payload.get("source_kind") or "user"),
            confidence=float(payload.get("confidence", 1.0)),
            validated=bool(payload.get("validated", True)),
            autobio_level=str(payload.get("autobio_level") or "specific"),
            anchors=payload.get("anchors") if isinstance(payload.get("anchors"), list) else None,
            safety_guard=bool(payload.get("safety_guard", False)),
        )
        return {
            "decision": "STORE",
            "stored": True,
            "turn": turn,
            "memory_id": row.get("memory_id") if row else None,
            "memory_key": memory_key,
            "admission": record,
            "evidence": decision["evidence"],
        }

    def memory_candidates(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(payload.get("session_id") or "") or None
        limit = max(1, min(200, int(payload.get("limit", 100))))
        rows = self.memory.candidate_conflicts(session_id=session_id, limit=limit)
        return {"session_id": session_id, "count": len(rows), "candidates": rows}

    def memory_candidates_export(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(payload.get("session_id") or "") or None
        rows = self.memory.candidate_conflicts(session_id=session_id, limit=10000)
        fmt = str(payload.get("format") or "jsonl").lower()
        if fmt == "markdown":
            content = render_candidates_markdown(rows, session_id or "all")
        elif fmt == "jsonl":
            lines = [json.dumps(row, ensure_ascii=False) for row in rows]
            content = "\n".join(lines) + ("\n" if lines else "")
        else:
            raise ServiceError("candidate export format must be jsonl or markdown")
        return {
            "format": fmt,
            "session_id": session_id,
            "count": len(rows),
            "content": content,
        }

    def memory_candidate_add(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(payload.get("session_id") or "")
        text = str(payload.get("text") or "")
        if not session_id or not text:
            raise ServiceError("memory candidate requires session_id and text")
        self._check_rate(session_id)
        existing = self.store.get(session_id)
        personality = (existing["personality"] if existing else payload.get("personality")) or DEFAULT_PERSONALITY
        cfg = self.config(personality)
        turn = int(payload.get("turn", self.memory.max_turn(session_id) + 1))
        row = self.memory.add(
            session_id, turn, text,
            str(payload.get("behavior") or "deliberate"),
            tags=list(payload.get("tags") or []) or ["candidate"],
            importance=float(payload.get("importance", 5.0) or 5.0),
            memory_key=str(payload.get("memory_key") or "") or None,
            anchors=payload.get("anchors") if isinstance(payload.get("anchors"), list) else None,
            safety_guard=bool(payload.get("safety_guard", False)),
            source_kind=str(payload.get("source_kind") or "inferred"),
            confidence=float(payload.get("confidence", 0.5) or 0.5),
            status="candidate",
        )
        conflicts = self.memory.candidate_conflicts(session_id=session_id, limit=200)
        enriched = next(
            (item for item in conflicts if item.get("memory_id") == row.get("memory_id")),
            {**dict(row), "conflicts": []},
        )
        return {"decision": "CANDIDATE", "candidate": enriched}

    def memory_candidate_edit(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(payload.get("session_id") or "")
        memory_id = str(payload.get("memory_id") or "")
        text = str(payload.get("text") or "")
        if not session_id or not memory_id or not text:
            raise ServiceError("candidate edit requires session_id, memory_id and text")
        self._check_rate(session_id)
        row = self.memory.update_candidate(
            session_id, memory_id, text,
            behavior=str(payload.get("behavior") or "") or None,
            importance=payload.get("importance"),
            safety_guard=(bool(payload.get("safety_guard"))
                          if "safety_guard" in payload else None),
        )
        if row is None:
            raise ServiceError("candidate not found", 404)
        return {"decision": "EDITED", "candidate": row}

    def memory_candidate_promote(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(payload.get("session_id") or "")
        memory_id = str(payload.get("memory_id") or "")
        if not session_id or not memory_id:
            raise ServiceError("candidate promote requires session_id and memory_id")
        self._check_rate(session_id)
        row = self.memory.promote_candidate(session_id, memory_id)
        if row is None:
            raise ServiceError("candidate not found", 404)
        self._emit_sync("promote_candidate", row)
        return {"decision": "PROMOTED", "memory_id": memory_id, "memory": row}

    def memory_candidate_dismiss(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(payload.get("session_id") or "")
        memory_id = str(payload.get("memory_id") or "")
        if not session_id or not memory_id:
            raise ServiceError("candidate dismiss requires session_id and memory_id")
        self._check_rate(session_id)
        row = self.memory.dismiss_candidate(
            session_id, memory_id, reason=str(payload.get("reason") or ""),
        )
        if row is None:
            raise ServiceError("candidate not found", 404)
        return {"decision": "DISMISSED", "memory_id": memory_id, "reason": row.get("dismiss_reason")}

    def memory_flag(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(payload.get("session_id") or "")
        if not session_id:
            raise ServiceError("memory flag requires session_id")
        memory_id = str(payload.get("memory_id") or "") or None
        memory_key = str(payload.get("memory_key") or "") or None
        if not memory_id and not memory_key:
            raise ServiceError("memory flag requires memory_id or memory_key")
        self._check_rate(session_id)
        guard = bool(payload.get("safety_guard", True))
        row = self.memory.set_safety_guard(
            session_id, memory_id=memory_id, memory_key=memory_key, guard=guard,
        )
        if row is None:
            raise ServiceError("memory not found", 404)
        self._emit_sync("flag", row)
        return {
            "decision": "FLAGGED",
            "memory_id": row.get("memory_id"),
            "memory_key": row.get("memory_key"),
            "safety_guard": bool(row.get("safety_guard")),
        }

    def memory_delete(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(payload.get("session_id") or "")
        if not session_id:
            raise ServiceError("memory delete requires session_id")
        self._check_rate(session_id)
        removed = self.memory.delete(
            session_id,
            memory_key=str(payload.get("memory_key") or "") or None,
            memory_id=str(payload.get("memory_id") or "") or None,
            text=str(payload.get("text") or "") or None,
        )
        if removed is None:
            return {
                "decision": "NOT_FOUND",
                "deleted": False,
                "memory_id": None,
                "memory_key": None,
            }
        return self._deleted_result(removed)

    def _deleted_result(self, removed: Dict[str, Any]) -> Dict[str, Any]:
        self._emit_sync("delete", removed)
        return {
            "decision": "DELETED",
            "deleted": True,
            "memory_id": removed.get("memory_id"),
            "memory_key": removed.get("memory_key"),
        }

    def _emit_sync(self, action: str, row: Dict[str, Any]) -> None:
        try:
            append_memory_event(self.memory_sync_path, {
                "action": action,
                "session_id": row.get("session_id"),
                "memory_id": row.get("memory_id"),
                "memory_key": row.get("memory_key"),
                "text": row.get("text"),
            })
        except OSError:
            pass

    def memory_correct(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(payload.get("session_id") or "")
        memory_key = str(payload.get("memory_key") or "")
        text = str(payload.get("text") or "")
        if not session_id or not memory_key or not text:
            raise ServiceError("memory correct requires session_id, memory_key and text")
        self._check_rate(session_id)
        turn = int(payload.get("turn", self.memory.max_turn(session_id) + 1))
        record = {
            "decision": "STORE",
            "forced": True,
            "forced_reason": "correction",
            "salience": 1.0,
            "probability": 1.0,
            "roll": None,
            "source": "correction",
        }
        row = self.memory.correct(
            session_id, memory_key, text, turn,
            behavior=str(payload.get("behavior") or "deliberate"),
            admission=record,
        )
        if row is None:
            raise ServiceError(f"memory_key {memory_key!r} not found", 404)
        self._emit_sync("correct", row)
        return {
            "decision": "CORRECTED",
            "memory_id": row.get("memory_id"),
            "memory_key": memory_key,
            "turn": turn,
            "admission": record,
        }

    def _memory_rng(self):
        return random.Random()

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

    # -- read-only telemetry ---------------------------------------------
    def telemetry(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Curated, read-only snapshot for the local monitor.

        It never calls decide(), never writes state, and never returns message
        text or memory content.
        """
        session_id = str(payload.get("session_id") or "pet:main")[:128]
        existing = self.store.get(session_id) if session_id else None
        personality = str(
            (existing or {}).get("personality")
            or payload.get("personality")
            or DEFAULT_PERSONALITY
        )
        cfg = self.config(personality)
        state = (existing or {}).get("state") or {}
        body = body_state_module.normalize(
            self.store.get_body_state(personality, session_id), personality
        )
        traits = state.get("traits") or dict(cfg.initial_traits)
        affect = state.get("affect") if isinstance(state.get("affect"), dict) else {}
        relationship = {"trust": 0.5, "affection": 0.0, "patience": 0.5,
                        "fatigue": 0.0, "safety": 0.5, "engagement": 0.5}
        stored_relationship = state.get("relationship")
        if isinstance(stored_relationship, dict):
            relationship.update(stored_relationship)
        if not stored_relationship:
            particles = state.get("state_particles") or {}
            rows = particles.get("particles") if isinstance(particles, dict) else None
            if isinstance(rows, list) and rows:
                names = particles.get("names") or list(rows[0].keys())
                for name in names:
                    values = [float(row[name]) for row in rows
                              if isinstance(row, dict) and isinstance(row.get(name), (int, float))]
                    if values:
                        relationship[name] = sum(values) / len(values)
                if "rapport" in relationship:
                    relationship["affection"] = relationship.pop("rapport")
        attention = []
        for row in (state.get("attention") or [])[:8]:
            if not isinstance(row, dict):
                continue
            attention.append({
                "kind": row.get("kind"),
                "source": row.get("source"),
                "stimulus_class": row.get("stimulus_class"),
                "salience": row.get("salience"),
                "urgency": row.get("urgency"),
                "novelty": row.get("novelty"),
            })
        last = AuditLogger.tail(self.audit_path, 1)
        last_row = last[-1] if last else {}
        memory_sessions = self.memory.session_ids()
        return {
            "at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "session_id": session_id,
            "personality": personality,
            "display_name": cfg.display_name,
            "schema_version": self.store.schema_version(),
            "turn": int(state.get("turn", 0) or 0),
            "traits": {k: round(float(v), 4) for k, v in traits.items()},
            "affect": {
                "valence": round(float(affect.get("valence", 0.0)), 4),
                "arousal": round(float(affect.get("arousal", 0.0)), 4),
                "tension": round(float(affect.get("tension", 0.0)), 4),
                "ref_valence": round(float(affect.get("ref_valence", 0.0)), 4),
                "ref_arousal": round(float(affect.get("ref_arousal", 0.25)), 4),
            },
            "affect_band": {
                "valence": round(float((cfg.affect_cfg.get("band") or {}).get("valence", 0.25)), 4),
                "arousal": round(float((cfg.affect_cfg.get("band") or {}).get("arousal", 0.15)), 4),
            },
            "body": {
                "energy": round(float(body.get("energy", 0.0)), 4),
                "sleep_debt": round(float(body.get("sleep_debt", 0.0)), 4),
                "tension": round(float(body.get("tension", 0.0)), 4),
                "asleep": bool(body.get("asleep", False)),
            },
            "relationship": {k: round(float(v), 4) for k, v in relationship.items() if isinstance(v, (int, float))},
            "last_decision": {
                "behavior": state.get("last_behavior"),
                "scenario": state.get("prev_scenario"),
                "turn": int(state.get("turn", 0) or 0),
            },
            "attention": attention,
            "memory": {"sessions": len(memory_sessions), "rows": self.memory.size()},
            "audit": {
                "last_at": last_row.get("timestamp"),
                "last_hash": bool(last_row.get("hash")),
                "last_audit_id": last_row.get("audit_id"),
            },
        }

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

