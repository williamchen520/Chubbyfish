import tempfile
import unittest
from pathlib import Path

from chubbyfish import person
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.memory import PersonalityMemory
from service.core import ChubbyService


class PersonIdentityTest(unittest.TestCase):
    def test_patch_and_status(self):
        model = person.apply_patch(
            person.empty("person:u"), {"canonical_name": "小鱼"}, confidence=0.95
        )
        state = person.name_status(model)
        self.assertEqual(state["status"], "known")
        self.assertIn("用户叫 小鱼", person.summary_for_prompt(model))

        model = person.apply_patch(model, {"canonical_name": "小鱼"}, confidence=0.30)
        state = person.name_status(model)
        self.assertEqual(state["status"], "tip")
        self.assertIn("名字想不起来", person.summary_for_prompt(model))
        self.assertIn("不要猜名字", person.summary_for_prompt(model))

    def test_service_creates_person_from_stated_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            service = ChubbyService(
                db_path=root / "sessions.db",
                audit_path=root / "audit.jsonl",
                memory_path=root / "memory.jsonl",
                auth_token="",
            )
            try:
                result = service.decide({
                    "session_id": "person-check",
                    "personality": "chubby_ab",
                    "text": "我叫小鱼，你好",
                })
                model = service.store.get_person("person:default")
                self.assertIsNotNone(model)
                self.assertEqual(model["canonical_name"], "小鱼")
                self.assertEqual(result["person_identity"]["canonical_name"], "小鱼")
                self.assertIn("【用户身份·最高优先级】", result["chat_directive"])
            finally:
                service.store.close()

    def test_memory_row_can_link_person(self):
        with tempfile.TemporaryDirectory() as tmp:
            memory = PersonalityMemory(Path(tmp) / "memory.jsonl")
            row = memory.add("s", 1, "记住：边界A", "set_boundary",
                             person_id="person:u")
            self.assertEqual(row["person_id"], "person:u")

    def test_identifier_resolution(self):
        model = person.apply_patch(
            person.empty("person:u"), {
                "canonical_name": "小鱼",
                "identifiers": {"face": ["face-1"], "voice": ["voice-1"]},
            }, confidence=0.95,
        )
        self.assertTrue(person.matches_identifier(model, face="face-1"))
        self.assertTrue(person.matches_identifier(model, voice="voice-1"))
        self.assertFalse(person.matches_identifier(model, face="other"))
        self.assertEqual(person.resolve([model], voice="voice-1")["person_id"], "person:u")

    def test_service_person_update_and_lookup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            service = ChubbyService(
                db_path=root / "sessions.db",
                audit_path=root / "audit.jsonl",
                memory_path=root / "memory.jsonl",
                auth_token="",
            )
            try:
                updated = service.person_update({
                    "person_id": "person:x",
                    "canonical_name": "阿微",
                    "identifiers": {"face": ["face-x"], "voice": []},
                })
                self.assertEqual(updated["person"]["canonical_name"], "阿微")
                found = service.person_get({"face": "face-x"})
                self.assertEqual(found["person"]["person_id"], "person:x")
            finally:
                service.store.close()

    def test_memory_recall_filters_other_people(self):
        with tempfile.TemporaryDirectory() as tmp:
            memory = PersonalityMemory(Path(tmp) / "memory.jsonl")
            memory.add("s", 1, "记住：边界A", "set_boundary", person_id="p1")
            memory.add("s", 2, "记住：边界A", "set_boundary", person_id="p2")
            rows = memory.recall("s", "边界", k=5, person_id="p1")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["person_id"], "p1")


if __name__ == "__main__":
    unittest.main()
