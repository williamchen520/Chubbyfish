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


if __name__ == "__main__":
    unittest.main()
