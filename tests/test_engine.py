import json
import tempfile
import unittest
from pathlib import Path

from chubbyfish.audit import AuditLogger
from chubbyfish.config import ConfigError, contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine, rare_choice_alert
from chubbyfish.memory import PersonalityMemory
from chubbyfish.traits import TraitModel
from chubbyfish.types import TRAITS, EmotionEvent, EventEnvelope, StepInput

CFG = load_config(contracts_dir() / "personalities" / "chubby_calm.json")


class AlternatingBackend:
    """Produces two very different distributions on alternating steps."""

    name = "dummy"

    def __init__(self) -> None:
        self.i = 0

    def logits(self, feats, cfg):
        z = [0.0] * len(cfg.behaviors)
        z[self.i % 2] = 8.0
        self.i += 1
        return z


class EngineTest(unittest.TestCase):
    def test_step_returns_valid_record(self):
        with PersonalityEngine(CFG, seed=1, audit=False) as engine:
            out = engine.step(StepInput("user_distress", turn=0, events=[EmotionEvent("user_distress")]))
        self.assertIn(out.behavior, CFG.behaviors)
        self.assertAlmostEqual(sum(out.probs.values()), 1.0, places=6)
        self.assertEqual(out.policy, "table")
        self.assertEqual(out.temperature, 1.0)
        self.assertEqual(set(out.probs), set(CFG.behaviors))
        self.assertLess(out.affect["valence"], 0.0)

    def test_tool_branch_is_hard_masked(self):
        with PersonalityEngine(CFG, seed=2, audit=False) as engine:
            out = engine.step(StepInput("tool_result", turn=0, tool_available=False))
        self.assertIn("tool_report", out.masked)
        self.assertEqual(out.probs["tool_report"], 0.0)
        self.assertEqual(out.eliminated_by["tool_report"]["aspect"], "tool")
        self.assertEqual(out.elimination_steps[0]["removed"], ["tool_report"])

    def test_no_elimination_when_all_branches_available(self):
        with PersonalityEngine(CFG, seed=2, audit=False) as engine:
            out = engine.step(StepInput("casual_chat", turn=0, tool_available=True))
        self.assertEqual(out.eliminated_by, {})
        self.assertEqual(out.elimination_steps, [])

    def test_rare_choice_alert(self):
        self.assertIsNone(rare_choice_alert(0.2, 0.08))
        alert = rare_choice_alert(0.05, 0.08)
        self.assertIn("rare_choice", alert)

    def test_rare_choice_is_audited(self):
        codemap = json.loads((contracts_dir() / "behavior_codemap.json").read_text(encoding="utf-8"))
        codemap.setdefault("audit", {})["rare_prob_threshold"] = 0.99
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "codemap.json"
            path.write_text(json.dumps(codemap, ensure_ascii=False), encoding="utf-8")
            cfg = load_config(contracts_dir() / "personalities" / "chubby_calm.json", path)
            with PersonalityEngine(cfg, seed=5, audit=False) as engine:
                out = engine.step(StepInput("casual_chat", turn=0))
        self.assertTrue(any(a.startswith("rare_choice") for a in out.alerts), out.alerts)

    def test_safety_and_scenario_aspects_are_ordered(self):
        codemap = json.loads((contracts_dir() / "behavior_codemap.json").read_text(encoding="utf-8"))
        codemap["masking"] = {
            "safety": {"enabled": True, "forbidden": ["banter"]},
            "scenario": {"enabled": True, "forbidden": {"casual_chat": ["probe"]}},
        }
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "codemap.json"
            path.write_text(json.dumps(codemap, ensure_ascii=False), encoding="utf-8")
            cfg = load_config(contracts_dir() / "personalities" / "chubby_calm.json", path)
            with PersonalityEngine(cfg, seed=3, audit=False) as engine:
                out = engine.step(StepInput("casual_chat", turn=0))
        self.assertEqual(out.eliminated_by["banter"]["aspect"], "safety")
        self.assertEqual(out.eliminated_by["probe"]["aspect"], "scenario")
        self.assertEqual([s["aspect"] for s in out.elimination_steps], ["safety", "scenario"])

    def test_no_emotion_leaves_traits_untouched(self):
        with PersonalityEngine(CFG, seed=3, audit=False) as engine:
            before = engine.trait_model.values
            for t in range(5):
                engine.step(StepInput("user_hostility", turn=t, events=[EmotionEvent("user_hostility")]))
            after = engine.trait_model.values
        self.assertEqual(before, after)

    def test_seed_reproducibility(self):
        def run(seed):
            with PersonalityEngine(CFG, seed=seed, audit=False) as engine:
                return [
                    engine.step(StepInput("casual_chat", turn=t, events=[])).behavior
                    for t in range(12)
                ]

        self.assertEqual(run(5), run(5))
        self.assertNotEqual(run(5), run(6))

    def test_audit_log_is_written_and_complete(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "audit.jsonl"
            with PersonalityEngine(CFG, seed=4, audit_path=path) as engine:
                engine.step(StepInput("user_praise", turn=0, events=[EmotionEvent("user_praise")],
                                      context_summary="用户表示感谢"))
                engine.step(StepInput("closing", turn=1))
            rows = AuditLogger.read(path)
            self.assertEqual(len(rows), 2)
            required = {"audit_id", "timestamp", "scenario", "traits", "affect", "logits",
                        "utilities", "probs", "sampled", "style", "alerts", "config_digest",
                        "policy", "eliminated_by", "elimination_steps", "temperature"}
            self.assertTrue(required.issubset(rows[0]), required - set(rows[0]))
            self.assertEqual(rows[0]["context_summary"], "用户表示感谢")
            self.assertEqual(rows[1]["prev_behavior"], rows[0]["sampled"])

    def test_jump_alert_fires_for_same_scenario(self):
        with PersonalityEngine(CFG, backend=AlternatingBackend(), seed=5, audit=False) as engine:
            engine.step(StepInput("casual_chat", turn=0))
            second = engine.step(StepInput("casual_chat", turn=1))
        self.assertTrue(any("behavior_jump" in a for a in second.alerts), second.alerts)

    def test_unknown_scenario_raises(self):
        with PersonalityEngine(CFG, seed=6, audit=False) as engine:
            with self.assertRaises(ConfigError):
                engine.step(StepInput("does_not_exist"))

    def test_unknown_event_raises(self):
        with PersonalityEngine(CFG, seed=7, audit=False) as engine:
            with self.assertRaises(ConfigError):
                engine.step(StepInput("casual_chat", events=[EmotionEvent("meteor_strike")]))

    def test_summary_reports_contract(self):
        with PersonalityEngine(CFG, seed=8, audit=False) as engine:
            summary = engine.summary()
        self.assertEqual(summary["personality_id"], "chubby_calm")
        self.assertEqual(len(summary["behaviors"]), 8)
        self.assertEqual(summary["config_digest"], CFG.digest)


    def test_memory_recall_reaches_output(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            with PersonalityEngine(CFG, seed=11, audit=False, memory=memory) as engine:
                engine.step(StepInput("task_request", turn=0, context_summary="我答应过帮你查资料"))
                out = engine.step(StepInput("task_request", turn=1, context_summary="那个资料查到了吗"))
            self.assertTrue(out.memories)
            self.assertIn("资料", out.memories[0]["text"])

    def test_memory_only_stores_significant_lines(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            with PersonalityEngine(CFG, seed=12, audit=False, memory=memory) as engine:
                engine.step(StepInput("casual_chat", turn=0, context_summary="今天好累啊"))
                engine.step(StepInput("task_request", turn=1, context_summary="我答应过帮你查资料"))
            self.assertEqual(memory.size(engine.run_id), 1)

    def test_step_message_routes_and_records_meta(self):
        with PersonalityEngine(CFG, seed=9, audit=False) as engine:
            out = engine.step_message("你根本没用，闭嘴")
        self.assertEqual(out.scenario, "user_hostility")
        self.assertEqual(out.scenario_meta["matched"], "hostility")

    def test_export_restore_roundtrip(self):
        with PersonalityEngine(CFG, seed=10, audit=False) as engine:
            engine.step(StepInput("user_distress", turn=0, events=[EmotionEvent("user_distress")]))
            engine.step(StepInput("casual_chat", turn=1))
            state = engine.export_state()
            valence, traits = engine.affect_state.valence, engine.trait_model.values
        with PersonalityEngine(CFG, seed=10, audit=False) as restored:
            restored.restore_state(state)
            self.assertEqual(restored.turn, 2)
            self.assertAlmostEqual(restored.affect_state.valence, valence, places=6)
            self.assertEqual(restored.trait_model.values, traits)
            out = restored.step(StepInput("casual_chat", turn=2))
            self.assertIn(out.behavior, CFG.behaviors)


class TraitModelTest(unittest.TestCase):
    def _model(self, **drift):
        cfg = {
            "traits": {"prudence": 0.5, "tact": 0.5, "inquiry": 0.5, "liveliness": 0.5, "empathy": 0.5},
            "bounds": {t: [0.0, 1.0] for t in TRAITS},
            "drift": {"enabled": True, "rate": 0.5, "max_step": 0.01,
                      "target": {t: 1.0 for t in TRAITS}, **drift},
        }
        return TraitModel(cfg)

    def test_bounds_clamp(self):
        model = TraitModel({
            "traits": {"prudence": 0.9, "tact": 0.5, "inquiry": 0.5, "liveliness": 0.5, "empathy": 0.5},
            "bounds": {"prudence": [0.0, 0.6]},
        })
        self.assertLessEqual(model.values["prudence"], 0.6)

    def test_drift_step_is_limited(self):
        model = self._model()
        before = model.values
        after = model.drift()
        for trait in TRAITS:
            self.assertLessEqual(abs(after[trait] - before[trait]), 0.01 + 1e-12)

    def test_drift_rejects_visible_step(self):
        with self.assertRaises(ValueError):
            self._model(max_step=0.05).drift()

    def test_drift_disabled_keeps_values(self):
        model = TraitModel({
            "traits": {"prudence": 0.5, "tact": 0.5, "inquiry": 0.5, "liveliness": 0.5, "empathy": 0.5},
            "drift": {"enabled": False},
        })
        self.assertEqual(model.drift(), model.values)


    def test_advance_elapsed_fast_forwards_without_an_event(self):
        engine = PersonalityEngine(CFG, seed=8, audit=False)
        try:
            first = engine.step(StepInput(
                "user_hostility", turn=0,
                events=[EmotionEvent("user_hostility", 1.0)],
                elapsed_seconds=0.0,
            ))
            before = abs(first.affect["valence"])
            engine.advance_elapsed(3600.0)
            after = abs(engine.affect_state.valence)
            self.assertLess(after, before)
            self.assertEqual(engine.turn, 1)
        finally:
            engine.close()

    def test_event_envelope_preserves_world_and_record_time(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "audit.jsonl"
            engine = PersonalityEngine(CFG, seed=9, audit_path=path)
            try:
                envelope = EventEnvelope(
                    type="user_hostility",
                    intensity=1.0,
                    occurred_at="2026-12-01T09:00:00+08:00",
                    recorded_at="2026-12-01T10:00:00+08:00",
                    source="import",
                    sequence=7,
                    event_id="evt-test",
                )
                engine.step(StepInput(
                    "user_hostility", turn=0, events=[envelope],
                    elapsed_seconds=0.0,
                ))
            finally:
                engine.close()
            rows = AuditLogger.read(path)
            event = rows[-1]["events"][0]
            self.assertEqual(event["event_id"], "evt-test")
            self.assertEqual(event["occurred_at"], "2026-12-01T09:00:00+08:00")
            self.assertEqual(event["recorded_at"], "2026-12-01T10:00:00+08:00")
            self.assertEqual(event["source"], "import")
            self.assertEqual(event["sequence"], 7)

    def test_real_elapsed_seconds_drive_affect_decay(self):
        def residual(seconds):
            engine = PersonalityEngine(CFG, seed=7, audit=False)
            try:
                engine.step(StepInput(
                    "user_hostility", turn=0,
                    events=[EmotionEvent("user_hostility", 1.0)],
                    elapsed_seconds=0.0,
                ))
                out = engine.step(StepInput(
                    "casual_chat", turn=1, elapsed_seconds=seconds,
                ))
                return abs(out.affect["valence"])
            finally:
                engine.close()

        self.assertGreater(residual(60.0), residual(3600.0))

if __name__ == "__main__":
    unittest.main()
