import unittest

from chubbyfish import attention
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.prompting import render_chat_anchor
from chubbyfish.types import EmotionEvent, StepInput

CFG = load_config(contracts_dir() / "personalities" / "mao.json")


class AttentionTest(unittest.TestCase):
    def test_capacity_and_prior_decay(self):
        prior = [{"kind": "memory", "text": "旧焦点", "salience": 0.9}]
        incoming = [
            {"kind": "intention", "text": f"任务{i}", "salience": 0.8}
            for i in range(8)
        ]
        focus = attention.select(prior, incoming, capacity=5)
        self.assertEqual(len(focus), 5)
        self.assertNotIn("旧焦点", [row["text"] for row in focus])
        self.assertEqual(focus[0]["text"], "任务0")

    def test_synthetic_prompt_is_not_a_candidate(self):
        prompt = "【你脑子里的记忆】【刚才和主人聊过】主人：你：测试"
        recalled = [{"text": prompt, "activation": 0.9, "importance": 8.0}]
        self.assertEqual(attention.candidates(recalled=recalled), [])
        focus = attention.select(
            prior=[{"kind": "memory", "text": prompt, "salience": 0.9}],
            incoming=[{"kind": "memory", "text": prompt, "salience": 0.9}],
        )
        self.assertEqual(focus, [])

    def test_engine_focus_and_inner_thought_reach_prompt(self):
        engine = PersonalityEngine(CFG, seed=12, audit=False)
        try:
            out = engine.step(StepInput(
                "casual_chat", turn=0,
                body_state={"energy": 0.2, "sleep_debt": 0.8, "tension": 0.7},
                due_intentions=[{"id": "i1", "text": "提醒主人交报告", "due_at": "2026-12-01T09:00:00+08:00"}],
                events=[EmotionEvent("user_hostility", 1.0)],
                elapsed_seconds=0.0,
            ))
        finally:
            engine.close()
        self.assertTrue(out.attention)
        self.assertTrue(out.inner_thought)
        text = render_chat_anchor(out, CFG)
        self.assertIn("【当前注意】", text)
        self.assertIn("内心：", text)


if __name__ == "__main__":
    unittest.main()
