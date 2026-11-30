import tempfile
import unittest
from pathlib import Path

from service.store import SessionStore


class SessionStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "sessions.db"
        self.store = SessionStore(self.path)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_roundtrip(self):
        state = {"traits": {"prudence": 0.8}, "affect": {"valence": -0.2, "arousal": 0.5}, "turn": 3}
        self.store.upsert("s1", "chubby_calm", state)
        row = self.store.get("s1")
        self.assertEqual(row["personality"], "chubby_calm")
        self.assertEqual(row["state"]["turn"], 3)
        self.assertEqual(self.store.count(), 1)

    def test_update_overwrites(self):
        self.store.upsert("s1", "chubby_calm", {"turn": 0})
        self.store.upsert("s1", "chubby_calm", {"turn": 5})
        self.assertEqual(self.store.get("s1")["state"]["turn"], 5)
        self.assertEqual(self.store.count(), 1)

    def test_delete(self):
        self.store.upsert("s1", "chubby_calm", {"turn": 0})
        self.assertTrue(self.store.delete("s1"))
        self.assertIsNone(self.store.get("s1"))
        self.assertFalse(self.store.delete("s1"))

    def test_persists_across_reopen(self):
        self.store.upsert("s1", "chubby_warm", {"turn": 7})
        self.store.close()
        reopened = SessionStore(self.path)
        try:
            self.assertEqual(reopened.get("s1")["state"]["turn"], 7)
        finally:
            reopened.close()


if __name__ == "__main__":
    unittest.main()
