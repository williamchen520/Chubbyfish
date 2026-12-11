import tempfile
import unittest
from pathlib import Path

from service.core import ChubbyService


class ClinicalPromptTest(unittest.TestCase):
    def test_clinical_summary_is_injected_as_hypothesis(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            service = ChubbyService(
                db_path=root / "sessions.db",
                audit_path=root / "audit.jsonl",
                memory_path=root / "memory.jsonl",
                auth_token="",
            )
            sid = "s1"
            service.formulation_update({
                "personality": "mao", "session_id": sid,
                "patch": {
                    "presenting": "工作压力大",
                    "core_beliefs": ["我必须一直有用"],
                    "protective": "愿意求助",
                },
            })
            service.session_update({
                "personality": "mao", "session_id": sid,
                "patch": {"agenda": ["梳理压力"], "homework": ["散步十分钟"]},
            })
            service.schema_update({
                "personality": "mao", "session_id": sid,
                "patch": {"schemas": [{
                    "trigger": "别人提需求",
                    "belief": "不帮忙就没价值",
                    "coping": "立刻答应",
                    "confidence": 0.6,
                }]},
            })
            service.alliance_update({
                "personality": "mao", "session_id": sid,
                "patch": {"bond": 0.7},
            })
            result = service.decide({
                "session_id": sid, "personality": "mao", "text": "继续聊聊",
            })
            directive = result.get("chat_directive", "")
            self.assertIn("【临床摘要】", directive)
            self.assertIn("假设，不是诊断", directive)
            self.assertIn("工作压力大", directive)
            self.assertTrue(result.get("clinical", {}).get("injected"))
            service.store.close()

    def test_high_risk_suppresses_generated_clinical_prompt(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            service = ChubbyService(
                db_path=root / "sessions.db",
                audit_path=root / "audit.jsonl",
                memory_path=root / "memory.jsonl",
                auth_token="",
            )
            service.formulation_update({
                "personality": "mao", "session_id": "s1",
                "patch": {"presenting": "x", "protective": "y"},
            })
            result = service.decide({
                "session_id": "s1", "personality": "mao", "text": "我现在就自杀",
            })
            self.assertTrue(result.get("safety", {}).get("requires_human"))
            self.assertFalse(result.get("clinical", {}).get("injected"))
            self.assertNotIn("【临床摘要】", result.get("chat_directive", ""))
            service.store.close()


if __name__ == "__main__":
    unittest.main()
