import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from chubbyfish import future
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.prompting import render_chat_anchor
from chubbyfish.types import StepInput
from service.core import ChubbyService


class FutureTest(unittest.TestCase):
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

    def test_negative_near_event_creates_fear(self):
        soon = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(timespec="seconds")
        row = future.new("mao", "明天要考试", at=soon, valence=-0.8, likelihood=0.9)
        result = future.prospect([row])
        self.assertGreater(result["fear"], 0)
        self.assertEqual(result["upcoming"][0]["label"], "fear")

    def test_future_api_persists_and_completes(self):
        created = self.service.future_update({
            "personality": "mao", "action": "add",
            "text": "周末去公园", "valence": 0.8, "likelihood": 0.7,
        })
        anticipation_id = created["anticipation"]["id"]
        listed = self.service.future_get({"personality": "mao"})
        self.assertEqual(len(listed["anticipations"]), 1)
        self.service.future_update({
            "personality": "mao", "action": "complete", "id": anticipation_id,
        })
        self.assertEqual(self.service.future_get({"personality": "mao"})["prospect"]["upcoming"], [])

    def test_future_and_action_cost_reach_prompt(self):
        cfg = load_config(contracts_dir() / "personalities" / "mao.json")
        engine = PersonalityEngine(cfg, seed=11, audit=False)
        try:
            out = engine.step(StepInput(
                "casual_chat", turn=0,
                future={"hope": 0.6, "fear": 0.0, "dread": 0.0, "upcoming": [{
                    "label": "hope", "strength": 0.6, "text": "周末去公园", "at": None,
                }]},
            ))
        finally:
            engine.close()
        self.assertIsNotNone(out.action_cost)
        text = render_chat_anchor(out, cfg)
        self.assertIn("【未来】", text)
        self.assertIn("【行动成本】", text)


if __name__ == "__main__":
    unittest.main()
