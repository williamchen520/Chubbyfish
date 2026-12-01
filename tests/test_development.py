import tempfile
import unittest
from pathlib import Path

from chubbyfish import development
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.prompting import render_chat_anchor
from chubbyfish.types import StepInput
from service.core import ChubbyService


class DevelopmentTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.service = ChubbyService(
            db_path=root / "sessions.db",
            audit_path=root / "audit.jsonl",
            memory_path=root / "memory.jsonl",
            rate_limit_per_minute=0,
            global_per_minute=0,
            auth_token="test-token",
        )

    def tearDown(self):
        self.service.store.close()
        self.tmp.cleanup()

    def test_practice_has_diminishing_returns_and_a_ceiling(self):
        state = development.empty("mao")
        last = 0.0
        for _ in range(40):
            state = development.practice(state, "查资料", True)
            level = state["skills"][0]["level"]
            self.assertGreaterEqual(level, last)
            self.assertLessEqual(level, 0.95)
            last = level
        self.assertGreater(state["skills"][0]["attempts"], 0)

    def test_development_api_persists_skill_and_life_event(self):
        self.service.development_update({
            "personality": "mao", "action": "practice",
            "skill": "查资料", "success": True, "source": "task",
        })
        self.service.development_update({
            "personality": "mao", "action": "life_event",
            "text": "主人今天夸我了", "kind": "praise", "impact": 0.6,
        })
        data = self.service.development_get({"personality": "mao"})
        self.assertEqual(data["development"]["skills"][0]["name"], "查资料")
        self.assertEqual(data["development"]["life_events"][0]["kind"], "praise")

    def test_development_reaches_prompt(self):
        state = development.empty("mao")
        state = development.practice(state, "查资料", True)
        state = development.life_event(state, "主人今天夸我了", kind="praise")
        cfg = load_config(contracts_dir() / "personalities" / "mao.json")
        engine = PersonalityEngine(cfg, seed=10, audit=False)
        try:
            out = engine.step(StepInput("casual_chat", turn=0, development=state))
        finally:
            engine.close()
        text = render_chat_anchor(out, cfg)
        self.assertIn("【成长】", text)
        self.assertIn("查资料", text)
        self.assertIn("主人今天夸我了", text)


if __name__ == "__main__":
    unittest.main()
