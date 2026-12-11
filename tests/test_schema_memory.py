import tempfile
import unittest
from pathlib import Path

from chubbyfish.schema_memory import SchemaMemoryStore
from service.core import ChubbyService


SCHEMA = {
    "name": "must-be-useful",
    "trigger": "别人提出需求",
    "belief": "如果我不帮忙，我就没有价值",
    "emotion": "焦虑",
    "coping": "立刻答应",
    "consequence": "过度承诺",
    "confidence": 0.55,
}


class SchemaMemoryTest(unittest.TestCase):
    def test_update_inherits_and_increments(self):
        with tempfile.TemporaryDirectory() as td:
            store = SchemaMemoryStore(Path(td) / "schemas.jsonl")
            first = store.update("mao", "s1", {"schemas": [SCHEMA]})
            second = store.update("mao", "s1", {
                "chapters": [{"title": "换城市", "period": "2024", "theme": "重新开始"}],
            })
            self.assertEqual(first["version"], 1)
            self.assertEqual(second["version"], 2)
            self.assertEqual(second["schemas"][0]["belief"], SCHEMA["belief"])
            self.assertEqual(second["chapters"][0]["title"], "换城市")
            self.assertTrue(second["not_a_diagnosis"])

    def test_schema_requires_trigger_and_belief(self):
        with tempfile.TemporaryDirectory() as td:
            store = SchemaMemoryStore(Path(td) / "schemas.jsonl")
            with self.assertRaises(ValueError):
                store.update("mao", "s1", {"schemas": [{"name": "x"}]})

    def test_chapter_requires_title(self):
        with tempfile.TemporaryDirectory() as td:
            store = SchemaMemoryStore(Path(td) / "schemas.jsonl")
            with self.assertRaises(ValueError):
                store.update("mao", "s1", {"chapters": [{"period": "2024"}]})

    def test_confidence_is_clamped(self):
        with tempfile.TemporaryDirectory() as td:
            store = SchemaMemoryStore(Path(td) / "schemas.jsonl")
            row = store.update("mao", "s1", {
                "schemas": [{**SCHEMA, "confidence": 3}],
            })
            self.assertEqual(row["schemas"][0]["confidence"], 1.0)

    def test_service_round_trip(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            service = ChubbyService(
                db_path=root / "sessions.db",
                audit_path=root / "audit.jsonl",
                memory_path=root / "memory.jsonl",
                auth_token="",
            )
            row = service.schema_update({
                "personality": "mao", "session_id": "s1",
                "patch": {"schemas": [SCHEMA]},
            })
            self.assertEqual(row["version"], 1)
            got = service.schema_get({"personality": "mao", "session_id": "s1"})
            self.assertEqual(got["schema_memory"]["schemas"][0]["name"], "must-be-useful")
            service.store.close()


if __name__ == "__main__":
    unittest.main()
