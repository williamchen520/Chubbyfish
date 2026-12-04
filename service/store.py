"""SQLite session persistence.

Only three things need to survive a restart: the trait vector, the affect
state, and the conversation cursor.  Everything else (config, weights) is
re-loadable from the contracts directory, and every decision is already in the
JSONL audit log.

Schema changes are forward-only migrations keyed by `meta.schema_version`:
each version is a sequence of callables applied in order inside one connection.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional


def _migration_001(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            session_id TEXT PRIMARY KEY,
            personality TEXT NOT NULL,
            state TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )


def _migration_002(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS self_models (
            personality TEXT PRIMARY KEY,
            model TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )


def _migration_003(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS intentions (
            id TEXT PRIMARY KEY,
            personality TEXT NOT NULL,
            data TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_intentions_personality "
        "ON intentions(personality)"
    )


def _migration_004(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS user_models (
            personality TEXT NOT NULL,
            user_id TEXT NOT NULL,
            data TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY(personality, user_id)
        )
        """
    )


def _migration_005(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS body_states (
            personality TEXT PRIMARY KEY,
            data TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )


def _migration_006(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS development (
            personality TEXT PRIMARY KEY,
            data TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )


def _migration_007(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS anticipations (
            id TEXT PRIMARY KEY,
            personality TEXT NOT NULL,
            data TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_anticipations_personality "
        "ON anticipations(personality)"
    )


def _migration_008(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS emotion_objects (
            personality TEXT NOT NULL,
            user_id TEXT NOT NULL,
            key TEXT NOT NULL,
            data TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY(personality, user_id, key)
        )
        """
    )


def _migration_009(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS screen_percepts (
            session_id TEXT PRIMARY KEY,
            data TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )


def _migration_010(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS body_states_v2 (
            personality TEXT NOT NULL,
            session_id TEXT NOT NULL DEFAULT '',
            data TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY(personality, session_id)
        )
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO body_states_v2(personality, session_id, data, updated_at)
        SELECT personality, '', data, updated_at FROM body_states
        """
    )


def _migration_011(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS person_identities (
            person_id TEXT PRIMARY KEY,
            data TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )


def _migration_012(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS social_states (
            personality TEXT NOT NULL,
            person_id TEXT NOT NULL,
            data TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (personality, person_id)
        )
        """
    )


MIGRATIONS = {
    1: (_migration_001,),
    2: (_migration_002,),
    3: (_migration_003,),
    4: (_migration_004,),
    5: (_migration_005,),
    6: (_migration_006,),
    7: (_migration_007,),
    8: (_migration_008,),
    9: (_migration_009,),
    10: (_migration_010,),
    11: (_migration_011,),
    12: (_migration_012,),
}
CURRENT_SCHEMA_VERSION = max(MIGRATIONS)


class SessionStore:
    def __init__(self, path: str | Path = "out/sessions.db") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._migrate()

    def _migrate(self) -> None:
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        row = self._conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
        current = int(row[0]) if row else 0
        if current > CURRENT_SCHEMA_VERSION:
            self._conn.close()
            raise RuntimeError(
                f"session store schema {current} is newer than supported {CURRENT_SCHEMA_VERSION}"
            )
        for version in range(current + 1, CURRENT_SCHEMA_VERSION + 1):
            for step in MIGRATIONS[version]:
                step(self._conn)
            self._conn.execute(
                "INSERT INTO meta(key, value) VALUES('schema_version', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (str(version),),
            )
        self._conn.commit()

    def get(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT personality, state, updated_at FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        if row is None:
            return None
        return {"personality": row[0], "state": json.loads(row[1]), "updated_at": row[2]}

    def upsert(self, session_id: str, personality: str, state: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        with self._lock:
            self._conn.execute(
                "INSERT INTO sessions(session_id, personality, state, updated_at) VALUES(?,?,?,?) "
                "ON CONFLICT(session_id) DO UPDATE SET personality=excluded.personality, "
                "state=excluded.state, updated_at=excluded.updated_at",
                (session_id, personality, json.dumps(state, ensure_ascii=False), now),
            )
            self._conn.commit()

    def get_self_model(self, personality: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT model, updated_at FROM self_models WHERE personality = ?",
                (personality,),
            ).fetchone()
        if row is None:
            return None
        model = json.loads(row[0])
        model["updated_at"] = row[1]
        return model

    def upsert_self_model(self, personality: str, model: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        with self._lock:
            self._conn.execute(
                "INSERT INTO self_models(personality, model, updated_at) VALUES(?,?,?) "
                "ON CONFLICT(personality) DO UPDATE SET model=excluded.model, "
                "updated_at=excluded.updated_at",
                (personality, json.dumps(model, ensure_ascii=False), now),
            )
            self._conn.commit()

    def get_intention(self, intention_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT data FROM intentions WHERE id = ?", (intention_id,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def list_intentions(self, personality: str) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT data FROM intentions WHERE personality = ? ORDER BY updated_at DESC",
                (personality,),
            ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def upsert_intention(self, intention: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        with self._lock:
            self._conn.execute(
                "INSERT INTO intentions(id, personality, data, updated_at) VALUES(?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET personality=excluded.personality, "
                "data=excluded.data, updated_at=excluded.updated_at",
                (
                    str(intention["id"]),
                    str(intention["personality"]),
                    json.dumps(intention, ensure_ascii=False),
                    now,
                ),
            )
            self._conn.commit()

    def get_person(self, person_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT data FROM person_identities WHERE person_id = ?", (person_id,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def list_people(self) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT data FROM person_identities ORDER BY updated_at DESC"
            ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def upsert_person(self, model: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        with self._lock:
            self._conn.execute(
                "INSERT INTO person_identities(person_id, data, updated_at) VALUES(?,?,?) "
                "ON CONFLICT(person_id) DO UPDATE SET data=excluded.data, "
                "updated_at=excluded.updated_at",
                (str(model.get("person_id", "")),
                 json.dumps(model, ensure_ascii=False), now),
            )
            self._conn.commit()

    def get_social(self, personality: str, person_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT data FROM social_states WHERE personality = ? AND person_id = ?",
                (personality, person_id),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def list_social(self, personality: str) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT data FROM social_states WHERE personality = ? ORDER BY updated_at DESC",
                (personality,),
            ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def upsert_social(self, personality: str, model: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        with self._lock:
            self._conn.execute(
                "INSERT INTO social_states(personality, person_id, data, updated_at) "
                "VALUES(?,?,?,?) ON CONFLICT(personality, person_id) DO UPDATE SET "
                "data=excluded.data, updated_at=excluded.updated_at",
                (personality, str(model.get("person_id", "")),
                 json.dumps(model, ensure_ascii=False), now),
            )
            self._conn.commit()

    def get_user_model(self, personality: str, user_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT data FROM user_models WHERE personality = ? AND user_id = ?",
                (personality, user_id),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def upsert_user_model(self, model: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        with self._lock:
            self._conn.execute(
                "INSERT INTO user_models(personality, user_id, data, updated_at) "
                "VALUES(?,?,?,?) ON CONFLICT(personality, user_id) DO UPDATE SET "
                "data=excluded.data, updated_at=excluded.updated_at",
                (
                    str(model["personality"]),
                    str(model["user_id"]),
                    json.dumps(model, ensure_ascii=False),
                    now,
                ),
            )
            self._conn.commit()

    def get_body_state(self, personality: str,
                       session_id: str = "") -> Optional[Dict[str, Any]]:
        with self._lock:
            if session_id:
                row = self._conn.execute(
                    "SELECT data FROM body_states_v2 WHERE personality = ? AND session_id = ?",
                    (personality, session_id),
                ).fetchone()
                return json.loads(row[0]) if row else None
            row = self._conn.execute(
                "SELECT data FROM body_states_v2 WHERE personality = ? AND session_id = ''",
                (personality,),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def upsert_body_state(self, state: Dict[str, Any], session_id: str = "") -> None:
        now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        with self._lock:
            self._conn.execute(
                "INSERT INTO body_states_v2(personality, session_id, data, updated_at) "
                "VALUES(?,?,?,?) ON CONFLICT(personality, session_id) DO UPDATE SET "
                "data=excluded.data, updated_at=excluded.updated_at",
                (str(state["personality"]), str(session_id or ""),
                 json.dumps(state, ensure_ascii=False), now),
            )
            self._conn.commit()

    def get_development(self, personality: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT data FROM development WHERE personality = ?", (personality,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def upsert_development(self, state: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        with self._lock:
            self._conn.execute(
                "INSERT INTO development(personality, data, updated_at) VALUES(?,?,?) "
                "ON CONFLICT(personality) DO UPDATE SET data=excluded.data, "
                "updated_at=excluded.updated_at",
                (str(state["personality"]), json.dumps(state, ensure_ascii=False), now),
            )
            self._conn.commit()

    def list_anticipations(self, personality: str) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT data FROM anticipations WHERE personality = ? ORDER BY updated_at DESC",
                (personality,),
            ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def get_anticipation(self, anticipation_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT data FROM anticipations WHERE id = ?", (anticipation_id,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def upsert_anticipation(self, row: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        with self._lock:
            self._conn.execute(
                "INSERT INTO anticipations(id, personality, data, updated_at) "
                "VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET personality=excluded.personality, "
                "data=excluded.data, updated_at=excluded.updated_at",
                (str(row["id"]), str(row["personality"]),
                 json.dumps(row, ensure_ascii=False), now),
            )
            self._conn.commit()

    def list_emotion_objects(self, personality: str, user_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT data FROM emotion_objects WHERE personality = ? AND user_id = ? "
                "ORDER BY updated_at DESC",
                (personality, user_id),
            ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def replace_emotion_objects(self, personality: str, user_id: str,
                                rows: List[Dict[str, Any]]) -> None:
        now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        with self._lock:
            self._conn.execute(
                "DELETE FROM emotion_objects WHERE personality = ? AND user_id = ?",
                (personality, user_id),
            )
            for row in rows:
                key = "|".join(str(row.get(k, "")) for k in ("name", "object", "cause"))
                self._conn.execute(
                    "INSERT INTO emotion_objects(personality, user_id, key, data, updated_at) "
                    "VALUES(?,?,?,?,?)",
                    (personality, user_id, key, json.dumps(row, ensure_ascii=False), now),
                )
            self._conn.commit()

    def get_screen_percepts(self, session_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT data FROM screen_percepts WHERE session_id = ?", (session_id,)
            ).fetchone()
        if row is None:
            return []
        try:
            data = json.loads(row[0])
        except json.JSONDecodeError:
            return []
        return list(data.get("percepts") or []) if isinstance(data, dict) else []

    def upsert_screen_percepts(self, session_id: str, percepts: List[Dict[str, Any]]) -> None:
        now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        with self._lock:
            self._conn.execute(
                "INSERT INTO screen_percepts(session_id, data, updated_at) VALUES(?,?,?) "
                "ON CONFLICT(session_id) DO UPDATE SET data=excluded.data, "
                "updated_at=excluded.updated_at",
                (session_id, json.dumps({"percepts": percepts}, ensure_ascii=False), now),
            )
            self._conn.commit()

    def clear_screen_percepts(self, session_id: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM screen_percepts WHERE session_id = ?", (session_id,))
            self._conn.commit()

    def delete(self, session_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def count(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0])

    def schema_version(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
            return int(row[0]) if row else 0

    def close(self) -> None:
        with self._lock:
            self._conn.close()
