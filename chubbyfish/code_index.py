"""SQLite ingest for deterministic code facts.

Stores what the parsers extracted; never executes code, resolves dependencies or
audits repositories.  Re-ingesting the same repository commit with the same
parser version is idempotent.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

SCHEMA_VERSION = 1
PARSER_VERSION = "manifest-v1+structure-v1"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS code_repositories (
  id INTEGER PRIMARY KEY,
  source TEXT NOT NULL,
  identifier TEXT NOT NULL,
  commit_sha TEXT NOT NULL,
  url TEXT NOT NULL DEFAULT '',
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL,
  UNIQUE(source, identifier, commit_sha)
);
CREATE TABLE IF NOT EXISTS code_parse_runs (
  id INTEGER PRIMARY KEY,
  repository_id INTEGER NOT NULL,
  parser_version TEXT NOT NULL,
  status TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  error TEXT,
  UNIQUE(repository_id, parser_version)
);
CREATE TABLE IF NOT EXISTS code_files (
  id INTEGER PRIMARY KEY,
  run_id INTEGER NOT NULL,
  path TEXT NOT NULL,
  language TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL DEFAULT '',
  parser TEXT NOT NULL DEFAULT '',
  parser_version TEXT NOT NULL DEFAULT '',
  errors_json TEXT NOT NULL DEFAULT '[]',
  UNIQUE(run_id, path)
);
CREATE TABLE IF NOT EXISTS code_version_facts (
  id INTEGER PRIMARY KEY,
  run_id INTEGER NOT NULL,
  path TEXT NOT NULL,
  ecosystem TEXT NOT NULL DEFAULT '',
  name TEXT NOT NULL,
  constraint_text TEXT NOT NULL DEFAULT '',
  resolved TEXT,
  source TEXT NOT NULL DEFAULT '',
  line INTEGER NOT NULL DEFAULT 1,
  raw TEXT NOT NULL DEFAULT '',
  confidence REAL NOT NULL DEFAULT 0.0,
  UNIQUE(run_id, path, ecosystem, name, constraint_text, source, line)
);
CREATE TABLE IF NOT EXISTS code_imports (
  id INTEGER PRIMARY KEY,
  run_id INTEGER NOT NULL,
  path TEXT NOT NULL,
  module TEXT NOT NULL DEFAULT '',
  name TEXT NOT NULL DEFAULT '',
  alias TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL DEFAULT '',
  line INTEGER NOT NULL DEFAULT 1,
  UNIQUE(run_id, path, module, name, alias, kind, line)
);
CREATE TABLE IF NOT EXISTS code_symbols (
  id INTEGER PRIMARY KEY,
  run_id INTEGER NOT NULL,
  path TEXT NOT NULL,
  symbol_type TEXT NOT NULL,
  name TEXT NOT NULL,
  line INTEGER NOT NULL DEFAULT 1,
  UNIQUE(run_id, path, symbol_type, name, line)
);
CREATE TABLE IF NOT EXISTS code_sources (
  id INTEGER PRIMARY KEY,
  run_id INTEGER NOT NULL,
  path TEXT NOT NULL,
  source_path TEXT NOT NULL,
  line INTEGER NOT NULL DEFAULT 1,
  UNIQUE(run_id, path, source_path, line)
);
CREATE TABLE IF NOT EXISTS code_commands (
  id INTEGER PRIMARY KEY,
  run_id INTEGER NOT NULL,
  path TEXT NOT NULL,
  name TEXT NOT NULL,
  line INTEGER NOT NULL DEFAULT 1,
  UNIQUE(run_id, path, name, line)
);
CREATE TABLE IF NOT EXISTS code_cursors (
  source TEXT NOT NULL,
  key TEXT NOT NULL,
  value TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY(source, key)
);
CREATE TABLE IF NOT EXISTS code_ingest_failures (
  id INTEGER PRIMARY KEY,
  source TEXT NOT NULL,
  identifier TEXT NOT NULL,
  commit_sha TEXT NOT NULL,
  error TEXT NOT NULL,
  created_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class CodeIndex:
    def __init__(self, path: str | Path = "out/code_index.db") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self.conn:
            self.conn.executescript(_SCHEMA)
            self.conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def close(self) -> None:
        with self._lock:
            self.conn.close()

    def _repository(self, source: str, identifier: str, commit_sha: str,
                    url: str) -> int:
        row = self.conn.execute(
            "SELECT id FROM code_repositories WHERE source=? AND identifier=? AND commit_sha=?",
            (source, identifier, commit_sha),
        ).fetchone()
        now = _now()
        if row:
            self.conn.execute(
                "UPDATE code_repositories SET last_seen=?, url=CASE WHEN ?='' THEN url ELSE ? END WHERE id=?",
                (now, url, url, row["id"]),
            )
            return int(row["id"])
        cur = self.conn.execute(
            "INSERT INTO code_repositories(source, identifier, commit_sha, url, first_seen, last_seen) VALUES(?,?,?,?,?,?)",
            (source, identifier, commit_sha, url, now, now),
        )
        return int(cur.lastrowid)

    def _ensure_run(self, repository_id: int, parser_version: str) -> Optional[int]:
        row = self.conn.execute(
            "SELECT id, status FROM code_parse_runs WHERE repository_id=? AND parser_version=?",
            (repository_id, parser_version),
        ).fetchone()
        if row:
            return None if str(row["status"]) == "complete" else int(row["id"])
        cur = self.conn.execute(
            "INSERT INTO code_parse_runs(repository_id, parser_version, status, started_at) VALUES(?,?,?,?)",
            (repository_id, parser_version, "running", _now()),
        )
        return int(cur.lastrowid)

    def _insert_fact(self, run_id: int, path: str, fact: Dict[str, Any]) -> None:
        self.conn.execute(
            """INSERT OR IGNORE INTO code_version_facts
               (run_id,path,ecosystem,name,constraint_text,resolved,source,line,raw,confidence)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (
                run_id, path, str(fact.get("ecosystem") or ""),
                str(fact.get("name") or ""), str(fact.get("constraint") or ""),
                fact.get("resolved"), str(fact.get("source") or ""),
                int(fact.get("line", 1) or 1), str(fact.get("raw") or ""),
                float(fact.get("confidence", 0.0) or 0.0),
            ),
        )

    def ingest_repository(self, *, source: str, identifier: str, commit_sha: str,
                          files: Iterable[Dict[str, Any]], url: str = "",
                          parser_version: str = PARSER_VERSION) -> Dict[str, Any]:
        """Ingest one parsed repository snapshot.

        ``files`` items may contain ``version`` (parse_file result) and/or
        ``structure`` (parse_structure result).  They are stored by path.
        """
        if not source or not identifier or not commit_sha:
            raise ValueError("source, identifier and commit_sha are required")
        files = list(files)
        with self._lock, self.conn:
            repository_id = self._repository(source, identifier, commit_sha, url)
            run_id = self._ensure_run(repository_id, parser_version)
            if run_id is None:
                return {
                    "duplicate": True,
                    "repository_id": repository_id,
                    "run_id": None,
                    "files": 0,
                    "version_facts": 0,
                }
            fact_count = 0
            import_count = symbol_count = source_count = command_count = 0
            for item in files:
                path = str(item.get("path") or "")
                if not path:
                    continue
                version = item.get("version") if isinstance(item.get("version"), dict) else {}
                structure = item.get("structure") if isinstance(item.get("structure"), dict) else {}
                errors = list(version.get("errors") or []) + list(structure.get("errors") or [])
                self.conn.execute(
                    """INSERT OR IGNORE INTO code_files
                       (run_id,path,language,kind,parser,parser_version,errors_json)
                       VALUES(?,?,?,?,?,?,?)""",
                    (
                        run_id, path, str(version.get("language") or structure.get("language") or ""),
                        str(version.get("kind") or ""), str(version.get("parser") or structure.get("parser") or ""),
                        str(version.get("parser_version") or structure.get("parser_version") or ""),
                        json.dumps(errors, ensure_ascii=False),
                    ),
                )
                for fact in (version.get("dependencies") or []) + (version.get("runtime") or []) + (
                    [version["package_version"]] if version.get("package_version") else []
                ):
                    if isinstance(fact, dict):
                        self._insert_fact(run_id, path, fact)
                        fact_count += 1
                for row in structure.get("imports") or []:
                    if not isinstance(row, dict):
                        continue
                    cur = self.conn.execute(
                        """INSERT OR IGNORE INTO code_imports
                           (run_id,path,module,name,alias,kind,line) VALUES(?,?,?,?,?,?,?)""",
                        (run_id, path, str(row.get("module") or ""), str(row.get("name") or ""),
                         str(row.get("alias") or ""), str(row.get("kind") or ""),
                         int(row.get("line", 1) or 1)),
                    )
                    import_count += cur.rowcount
                for symbol_type, rows in (structure.get("symbols") or {}).items():
                    for row in rows or []:
                        if not isinstance(row, dict):
                            continue
                        cur = self.conn.execute(
                            """INSERT OR IGNORE INTO code_symbols
                               (run_id,path,symbol_type,name,line) VALUES(?,?,?,?,?)""",
                            (run_id, path, str(symbol_type), str(row.get("name") or ""),
                             int(row.get("line", 1) or 1)),
                        )
                        symbol_count += cur.rowcount
                for row in structure.get("sources") or []:
                    if not isinstance(row, dict):
                        continue
                    cur = self.conn.execute(
                        """INSERT OR IGNORE INTO code_sources
                           (run_id,path,source_path,line) VALUES(?,?,?,?)""",
                        (run_id, path, str(row.get("path") or ""), int(row.get("line", 1) or 1)),
                    )
                    source_count += cur.rowcount
                for row in structure.get("commands") or []:
                    if not isinstance(row, dict):
                        continue
                    cur = self.conn.execute(
                        """INSERT OR IGNORE INTO code_commands
                           (run_id,path,name,line) VALUES(?,?,?,?)""",
                        (run_id, path, str(row.get("name") or ""), int(row.get("line", 1) or 1)),
                    )
                    command_count += cur.rowcount
            self.conn.execute(
                "UPDATE code_parse_runs SET status='complete', finished_at=? WHERE id=?",
                (_now(), run_id),
            )
            return {
                "duplicate": False,
                "repository_id": repository_id,
                "run_id": run_id,
                "files": len(files),
                "version_facts": fact_count,
                "imports": import_count,
                "symbols": symbol_count,
                "sources": source_count,
                "commands": command_count,
            }

    def record_failure(self, source: str, identifier: str, commit_sha: str,
                       error: str) -> None:
        with self._lock, self.conn:
            self.conn.execute(
                "INSERT INTO code_ingest_failures(source,identifier,commit_sha,error,created_at) VALUES(?,?,?,?,?)",
                (source, identifier, commit_sha, str(error)[:1000], _now()),
            )

    def cursor_get(self, source: str, key: str) -> Optional[str]:
        with self._lock:
            row = self.conn.execute(
                "SELECT value FROM code_cursors WHERE source=? AND key=?",
                (source, key),
            ).fetchone()
        return str(row["value"]) if row else None

    def cursor_set(self, source: str, key: str, value: str) -> None:
        with self._lock, self.conn:
            self.conn.execute(
                """INSERT INTO code_cursors(source,key,value,updated_at) VALUES(?,?,?,?)
                   ON CONFLICT(source,key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at""",
                (source, key, str(value), _now()),
            )

    def quality_report(self) -> Dict[str, Any]:
        with self._lock:
            stats = self.stats()
            facts_by_ecosystem = {
                str(row["ecosystem"]): int(row["count"])
                for row in self.conn.execute(
                    "SELECT ecosystem, COUNT(*) AS count FROM code_version_facts GROUP BY ecosystem"
                )
            }
            files_by_language = {
                str(row["language"]): int(row["count"])
                for row in self.conn.execute(
                    "SELECT language, COUNT(*) AS count FROM code_files GROUP BY language"
                )
            }
            files_with_errors = int(self.conn.execute(
                "SELECT COUNT(*) FROM code_files WHERE errors_json != '[]'"
            ).fetchone()[0])
            repos_with_facts = int(self.conn.execute(
                "SELECT COUNT(DISTINCT r.repository_id) FROM code_parse_runs r "
                "JOIN code_version_facts f ON f.run_id=r.id"
            ).fetchone()[0])
            return {
                **stats,
                "facts_by_ecosystem": facts_by_ecosystem,
                "files_by_language": files_by_language,
                "files_with_errors": files_with_errors,
                "repos_with_facts": repos_with_facts,
            }

    def stats(self) -> Dict[str, int]:
        with self._lock:
            tables = (
                "code_repositories", "code_parse_runs", "code_files",
                "code_version_facts", "code_imports", "code_symbols",
                "code_sources", "code_commands", "code_ingest_failures",
            )
            return {
                table: int(self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                for table in tables
            }
