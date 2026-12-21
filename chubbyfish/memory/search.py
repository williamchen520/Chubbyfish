"""In-memory FTS5 index over active memory rows.

Only hashes of character tokens and anchor hashes are indexed; the plaintext
memory text is never written to the index database.  The index is a search
candidate layer, not a replacement for ACT-R recall.
"""

from __future__ import annotations

import hashlib
import sqlite3
from typing import Dict, Iterable, List, Optional, Sequence

from .anchors import extract_anchors, hash_anchors
from .tokens import _tokens


def _term(value: str) -> str:
    return "t" + hashlib.sha256(str(value).encode("utf-8")).hexdigest()[:32]


def _terms_for(text: str) -> List[str]:
    terms = {_term(token) for token in _tokens(text)}
    terms.update("a" + value for value in hash_anchors(extract_anchors(text)))
    return sorted(terms)


class MemorySearchIndex:
    def __init__(self) -> None:
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute(
            "CREATE VIRTUAL TABLE memory_fts USING fts5("
            "session_id UNINDEXED, memory_id UNINDEXED, terms)"
        )

    def close(self) -> None:
        self.conn.close()

    def build(self, rows: Iterable[Dict]) -> None:
        self.conn.execute("DELETE FROM memory_fts")
        insert = self.conn.execute
        for row in rows:
            if str(row.get("status", "active")) != "active":
                continue
            text = str(row.get("text", ""))
            terms = _terms_for(text)
            if not terms:
                continue
            insert(
                "INSERT INTO memory_fts(session_id, memory_id, terms) VALUES(?,?,?)",
                (str(row.get("session_id") or ""), str(row.get("memory_id") or ""),
                 " ".join(terms)),
            )
        self.conn.commit()

    def search(self, session_id: str, query: str, limit: int = 20) -> List[str]:
        terms = _terms_for(query)
        if not terms:
            return []
        match = " OR ".join(f'"{term}"' for term in terms)
        rows = self.conn.execute(
            "SELECT memory_id FROM memory_fts "
            "WHERE session_id = ? AND memory_fts MATCH ? "
            "ORDER BY bm25(memory_fts) LIMIT ?",
            (str(session_id or ""), match, max(1, int(limit))),
        ).fetchall()
        return [str(row[0]) for row in rows]
