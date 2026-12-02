import tempfile
import time
import unittest
from pathlib import Path

from chubbyfish import echo
from chubbyfish.affect import AffectModel, AffectState
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.memory import PersonalityMemory
from chubbyfish.types import StepInput

CFG = load_config(contracts_dir() / "personalities" / "mao.json")


class EchoTest(unittest.TestCase):
    def test_disabled_is_zero(self):
        result = echo.estimate([{"affect_tag": {"v": -0.5, "a": 0.2}}], cfg={})
        self.assertFalse(result["enabled"])
        self.assertEqual(result["strength"], 0.0)

    def test_negative_and_positive_have_asymmetric_fade(self):
        now = time.time()
        cfg = {"enabled": True, "gain": 0.3, "max_echo": 0.25,
               "fade_half_life_days": {"negative": 30, "positive": 120}}
        negative = echo.estimate([{
            "affect_tag": {"v": -0.6, "a": 0.0}, "recall_probability": 1.0,
            "created_at": now - 20 * 86400, "memory_id": "neg",
        }], now=now, cfg=cfg)
        positive = echo.estimate([{
            "affect_tag": {"v": 0.6, "a": 0.0}, "recall_probability": 1.0,
            "created_at": now - 20 * 86400, "memory_id": "pos",
        }], now=now, cfg=cfg)
        self.assertLess(negative["dv"], 0)
        self.assertGreater(positive["dv"], 0)
        # Negative fade is faster (30d) than positive (120d), so its echo is smaller.
        self.assertLess(abs(negative["dv"]), abs(positive["dv"]))
        self.assertEqual(negative["sources"][0]["memory_id"], "neg")

    def test_echo_cooldown_and_repeat_penalty(self):
        now = time.time()
        cfg = {"enabled": True, "gain": 0.3, "max_echo": 0.25,
               "cooldown_turns": 4, "max_per_memory": 2, "repeat_penalty": 0.5}
        row = {"affect_tag": {"v": -0.6, "a": 0.0}, "recall_probability": 1.0,
               "created_at": now, "memory_id": "m1"}
        history = {}
        first = echo.estimate([row], now=now, cfg=cfg, turn=1, history=history)
        self.assertGreater(abs(first["dv"]), 0)
        echo.remember(history, first, 1)
        blocked = echo.estimate([row], now=now, cfg=cfg, turn=2, history=history)
        self.assertEqual(blocked["sources"], [])
        later = echo.estimate([row], now=now, cfg=cfg, turn=6, history=history)
        self.assertTrue(later["sources"])
        self.assertLess(abs(later["dv"]), abs(first["dv"]))

    def test_neutral_guard_suppresses_echo(self):
        cfg = {"enabled": True, "neutral_guard": True}
        result = echo.estimate(
            [{"affect_tag": {"v": -0.8, "a": 0.2}, "memory_id": "m"}],
            cfg=cfg, neutral=True,
        )
        self.assertEqual(result["reason"], "neutral_input")
        self.assertEqual(result["dv"], 0.0)

    def test_echo_flows_through_engine_recall(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            memory.add("echo-engine", 0, "alpha beta", "probe",
                       affect_tag={"v": -0.6, "a": 0.2})
            engine = PersonalityEngine(CFG, seed=21, audit=False, memory=memory,
                                       run_id="echo-engine")
            try:
                out = engine.step(StepInput(
                    "casual_chat", turn=1, context_summary="alpha beta",
                    elapsed_seconds=0.0,
                ))
            finally:
                engine.close()
            self.assertTrue(out.echo["enabled"])
            self.assertGreater(out.echo["strength"], 0)
            self.assertLess(out.echo["dv"], 0)
            self.assertTrue(out.echo["sources"])

    def test_reconsolidation_moves_tag_toward_current_mood(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            row = memory.add("s", 0, "alpha beta", "probe",
                             affect_tag={"v": -0.8, "a": 0.0})
            updated = memory.reconsolidate(
                "s", [{"memory_id": row["memory_id"]}], {"v": 0.5, "a": 0.0}, rate=0.05
            )
            self.assertEqual(len(updated), 1)
            stored = memory._cache["s"][0]["affect_tag"]
            self.assertGreater(stored["v"], -0.8)
            self.assertLess(stored["v"], -0.7)

    def test_affect_tag_is_deviation_from_reference(self):
        model = AffectModel(CFG.affect_cfg)
        tag = model.tag(AffectState(0.4, 0.6))
        self.assertGreater(tag["v"], 0.2)
        self.assertGreater(tag["a"], 0.2)


if __name__ == "__main__":
    unittest.main()
