import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from service.store import CURRENT_SCHEMA_VERSION, SessionStore


class StoreMigrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "sessions.db"

    def tearDown(self):
        self.tmp.cleanup()

    def test_new_database_records_current_version(self):
        store = SessionStore(self.path)
        self.assertEqual(store.schema_version(), CURRENT_SCHEMA_VERSION)
        store.close()
        reopened = SessionStore(self.path)
        self.assertEqual(reopened.schema_version(), CURRENT_SCHEMA_VERSION)
        reopened.close()

    def test_legacy_database_without_meta_is_migrated(self):
        conn = sqlite3.connect(self.path)
        conn.execute(
            "CREATE TABLE sessions (session_id TEXT PRIMARY KEY, personality TEXT NOT NULL, "
            "state TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT INTO sessions VALUES(?,?,?,?)",
            ("old", "chubby_calm", json.dumps({"turn": 7}), "2026-01-01T00:00:00+08:00"),
        )
        conn.commit()
        conn.close()

        store = SessionStore(self.path)
        self.assertEqual(store.schema_version(), CURRENT_SCHEMA_VERSION)
        row = store.get("old")
        self.assertEqual(row["personality"], "chubby_calm")
        self.assertEqual(row["state"]["turn"], 7)
        store.close()

    def test_future_schema_refuses_to_start(self):
        conn = sqlite3.connect(self.path)
        conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        conn.execute("INSERT INTO meta VALUES('schema_version', '99')")
        conn.commit()
        conn.close()
        with self.assertRaises(RuntimeError):
            SessionStore(self.path)

    def test_body_state_is_isolated_by_session(self):
        store = SessionStore(self.path)
        store.upsert_body_state({"personality": "chubby_ab", "energy": 0.2}, "session-a")
        store.upsert_body_state({"personality": "chubby_ab", "energy": 0.8}, "session-b")
        self.assertEqual(store.get_body_state("chubby_ab", "session-a")["energy"], 0.2)
        self.assertEqual(store.get_body_state("chubby_ab", "session-b")["energy"], 0.8)
        self.assertIsNone(store.get_body_state("chubby_ab", "session-c"))
        store.upsert_body_state({"personality": "chubby_ab", "energy": 0.5})
        self.assertEqual(store.get_body_state("chubby_ab")["energy"], 0.5)
        self.assertEqual(store.get_body_state("chubby_ab", "session-a")["energy"], 0.2)
        store.close()


if __name__ == "__main__":
    unittest.main()
