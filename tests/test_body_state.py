import tempfile
import unittest
from pathlib import Path

from chubbyfish import body_state
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.prompting import render_chat_anchor
from chubbyfish.types import StepInput
from service.core import ChubbyService


class BodyStateTest(unittest.TestCase):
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

    def test_awake_and_asleep_have_opposite_energy_effects(self):
        state = body_state.empty("mao")
        awake = body_state.advance(state, 8 * 3600)
        asleep = body_state.advance({**state, "asleep": True}, 8 * 3600)
        self.assertLess(awake["energy"], state["energy"])
        self.assertGreater(asleep["energy"], state["energy"])
        self.assertGreater(awake["sleep_debt"], asleep["sleep_debt"])

    def test_body_bias_has_neutral_guard_and_cap(self):
        state = {"energy": 0.0, "sleep_debt": 1.0, "tension": 1.0, "pain": 0.0}
        cfg = {"neutral_guard": True, "gain": 0.6, "max_abs": 0.15}
        neutral = body_state.affect_bias(state, cfg, neutral=True)
        self.assertEqual(neutral, {"dv": 0.0, "da": 0.0})
        eventful = body_state.affect_bias(state, cfg, neutral=False)
        self.assertLess(eventful["dv"], 0)
        self.assertGreater(eventful["da"], 0)
        self.assertGreaterEqual(eventful["dv"], -0.15)
        self.assertLessEqual(eventful["da"], 0.15)

    def test_body_api_persists_and_sleeps(self):
        slept = self.service.body_update({"personality": "mao", "action": "sleep"})
        self.assertTrue(slept["body_state"]["asleep"])
        loaded = self.service.body_get({"personality": "mao"})
        self.assertTrue(loaded["body_state"]["asleep"])
        woke = self.service.body_update({"personality": "mao", "action": "wake"})
        self.assertFalse(woke["body_state"]["asleep"])

    def test_action_cost_is_written_back_after_decide(self):
        before = self.service.body_get({"personality": "mao"})["body_state"]
        result = self.service.decide({
            "personality": "mao", "text": "帮我查资料", "user_id": "u-body",
        })
        after = result["body_state"]
        cost = result["action_cost"]
        self.assertAlmostEqual(
            before["energy"] - after["energy"], cost["energy"], places=5
        )
        self.assertAlmostEqual(
            after["tension"] - before["tension"], cost["tension"], places=5
        )

    def test_regulation_cost_is_written_back(self):
        before = self.service.body_get({"personality": "mao"})["body_state"]
        result = self.service.decide({
            "personality": "mao",
            "text": "你根本没用",
            "events": [{"type": "user_hostility", "intensity": 1.0}],
            "regulation": "suppression",
        })
        after = result["body_state"]
        reg_cost = result["emotion_regulation"]["cost"]
        action_cost = result["action_cost"]
        self.assertGreater(reg_cost["tension"], 0)
        self.assertAlmostEqual(
            after["tension"] - before["tension"],
            action_cost["tension"] + reg_cost["tension"],
            places=5,
        )
        self.assertAlmostEqual(
            after["sleep_debt"] - before["sleep_debt"],
            reg_cost["fatigue"],
            places=5,
        )

    def test_body_reaches_prompt(self):
        state = body_state.empty("mao")
        state["energy"] = 0.2
        state["sleep_debt"] = 0.8
        cfg = load_config(contracts_dir() / "personalities" / "mao.json")
        engine = PersonalityEngine(cfg, seed=4, audit=False)
        try:
            out = engine.step(StepInput("casual_chat", turn=0, body_state=state))
        finally:
            engine.close()
        text = render_chat_anchor(out, cfg)
        self.assertIn("【身体】", text)
        self.assertIn("精力偏低", text)
        self.assertIn("睡眠债偏高", text)


if __name__ == "__main__":
    unittest.main()
