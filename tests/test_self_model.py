import tempfile
import unittest
from pathlib import Path

from chubbyfish import self_model
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.prompting import render_chat_anchor
from chubbyfish.types import StepInput
from service.core import ChubbyService


class SelfModelTest(unittest.TestCase):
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

    def test_self_model_persists_across_service_instances(self):
        updated = self.service.self_update({
            "personality": "chubby_calm",
            "patch": {
                "values": ["不假装人类"],
                "boundaries": ["不接受辱骂"],
                "commitments": [{"text": "帮主人查资料", "due_at": "2026-12-02"}],
            },
            "source": "test",
            "confidence": 0.9,
        })
        self.assertEqual(updated["self_model"]["values"][0]["source"], "test")
        self.service.store.close()
        reopened = ChubbyService(
            db_path=Path(self.tmp.name) / "sessions.db",
            audit_path=Path(self.tmp.name) / "audit.jsonl",
            memory_path=Path(self.tmp.name) / "memory.jsonl",
            rate_limit_per_minute=0,
            global_per_minute=0,
            auth_token="test-token",
        )
        try:
            loaded = reopened.self_get({"personality": "chubby_calm"})
            self.assertEqual(loaded["self_model"]["values"][0]["text"], "不假装人类")
            self.assertEqual(loaded["self_model"]["commitments"][0]["status"], "open")
        finally:
            reopened.store.close()

    def test_same_self_fact_is_reinforced_not_duplicated(self):
        for confidence in (0.6, 0.95):
            self.service.self_update({
                "personality": "chubby_calm",
                "patch": {"values": ["保持诚实"]},
                "source": "test",
                "confidence": confidence,
            })
        model = self.service.self_get({"personality": "chubby_calm"})["self_model"]
        self.assertEqual(len(model["values"]), 1)
        self.assertAlmostEqual(model["values"][0]["confidence"], 0.95, places=4)

    def test_self_model_is_rendered_in_prompt(self):
        model = self_model.empty("chubby_calm", "小肥鱼")
        model = self_model.apply_patch(model, {
            "values": ["保持诚实"],
            "boundaries": ["不接受辱骂"],
        }, source="test")
        cfg = load_config(contracts_dir() / "personalities" / "chubby_calm.json")
        engine = PersonalityEngine(cfg, seed=2, audit=False)
        try:
            out = engine.step(StepInput("casual_chat", turn=0, self_model=model))
        finally:
            engine.close()
        self.assertIn("self_model", out.as_dict())
        self.assertIn("【自我】", render_chat_anchor(out, cfg))
        self.assertIn("保持诚实", render_chat_anchor(out, cfg))


if __name__ == "__main__":
    unittest.main()
