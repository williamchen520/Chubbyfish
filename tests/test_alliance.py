import tempfile
import unittest
from pathlib import Path

from chubbyfish.alliance import AllianceStore
from service.core import ChubbyService


class AllianceTest(unittest.TestCase):
    def test_update_inherits_fields_and_increments(self):
        with tempfile.TemporaryDirectory() as td:
            store = AllianceStore(Path(td) / "alliances.jsonl")
            first = store.update("mao", "s1", {
                "bond": 0.6,
                "goals": ["把材料交完"],
                "attachment_style": "secure",
            })
            second = store.update("mao", "s1", {"tasks": ["确认周五"]})
            self.assertEqual(first["version"], 1)
            self.assertEqual(second["version"], 2)
            self.assertEqual(second["goals"], ["把材料交完"])
            self.assertEqual(second["bond"], 0.6)
            self.assertTrue(second["not_a_diagnosis"])

    def test_rupture_and_repair(self):
        with tempfile.TemporaryDirectory() as td:
            store = AllianceStore(Path(td) / "alliances.jsonl")
            ruptured = store.event("mao", "s1", "rupture", "刚才打断了她")
            self.assertEqual(len(ruptured["ruptures"]), 1)
            self.assertFalse(ruptured["ruptures"][0]["repaired"])
            repaired = store.event("mao", "s1", "repair", "我重新听你说")
            self.assertTrue(repaired["ruptures"][0]["repaired"])
            self.assertEqual(len(repaired["repairs"]), 1)

    def test_unknown_style_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            store = AllianceStore(Path(td) / "alliances.jsonl")
            with self.assertRaises(ValueError):
                store.update("mao", "s1", {"attachment_style": "诊断标签"})

    def test_repair_requires_target(self):
        with tempfile.TemporaryDirectory() as td:
            store = AllianceStore(Path(td) / "alliances.jsonl")
            with self.assertRaises(ValueError):
                store.event("mao", "s1", "repair", "没有破裂")

    def test_service_round_trip(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            service = ChubbyService(
                db_path=root / "sessions.db",
                audit_path=root / "audit.jsonl",
                memory_path=root / "memory.jsonl",
                auth_token="",
            )
            row = service.alliance_update({
                "personality": "mao", "session_id": "s1",
                "patch": {"bond": 0.7, "goals": ["继续聊"]},
            })
            self.assertEqual(row["version"], 1)
            got = service.alliance_get({"personality": "mao", "session_id": "s1"})
            self.assertEqual(got["alliance"]["goals"], ["继续聊"])
            service.store.close()


if __name__ == "__main__":
    unittest.main()
