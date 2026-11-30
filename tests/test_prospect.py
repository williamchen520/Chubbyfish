import json
import tempfile
import unittest
from pathlib import Path

from chubbyfish import prospect
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.explain import explain_table

BASE = contracts_dir()


class ProspectTest(unittest.TestCase):
    def test_adjust_penalises_only_losses(self):
        refs = {"a": 0.0, "b": 0.0, "c": 0.0}
        self.assertEqual(prospect.adjust([-1.0, 0.0, 1.0], refs, ["a", "b", "c"], 1.0), [-2.0, 0.0, 1.0])
        self.assertEqual(prospect.adjust([-1.0], {"a": 1.0}, ["a"], 2.0), [-5.0])

    def test_reference_defaults_to_scenario_base(self):
        cfg = load_config(BASE / "personalities" / "chubby_calm.json")
        refs = prospect.reference_utilities(cfg, "user_distress")
        self.assertEqual(set(refs), set(cfg.behaviors))
        self.assertEqual(refs["soothe"], float(cfg.scenario("user_distress")["base_logits"]["soothe"]))

    def test_engine_applies_reference_adjustment(self):
        from chubbyfish.engine import PersonalityEngine
        from chubbyfish.types import StepInput

        codemap = json.loads((BASE / "behavior_codemap.json").read_text(encoding="utf-8"))
        codemap["prospect"] = {"enabled": True, "loss_aversion": 1.0, "reference": {}}
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "codemap.json"
            path.write_text(json.dumps(codemap, ensure_ascii=False), encoding="utf-8")
            cfg = load_config(BASE / "personalities" / "chubby_calm.json", path)
            plain = load_config(BASE / "personalities" / "chubby_calm.json")
            with PersonalityEngine(cfg, seed=1, audit=False) as engine:
                adjusted = engine.step(StepInput("user_hostility", turn=0))
            with PersonalityEngine(plain, seed=1, audit=False) as engine:
                base = engine.step(StepInput("user_hostility", turn=0))
        refs = prospect.reference_utilities(cfg, "user_hostility")
        expected = prospect.adjust(
            [base.logits[b] for b in cfg.behaviors], refs, cfg.behaviors, 1.0
        )
        for behavior, value in zip(cfg.behaviors, expected):
            self.assertAlmostEqual(adjusted.logits[behavior], value, places=4)

    def test_explain_includes_prospect_term(self):
        codemap = json.loads((BASE / "behavior_codemap.json").read_text(encoding="utf-8"))
        codemap["prospect"] = {"enabled": True, "loss_aversion": 1.0, "reference": {}}
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "codemap.json"
            path.write_text(json.dumps(codemap, ensure_ascii=False), encoding="utf-8")
            cfg = load_config(BASE / "personalities" / "chubby_calm.json", path)
            explanation = explain_table(cfg, cfg.initial_traits(), "user_distress", -0.5, 0.7)
        branches = explanation["branches"]
        self.assertTrue(any(
            term["name"] == "prospect:loss"
            for branch in branches.values()
            for term in branch["terms"]
        ))
        for branch in branches.values():
            self.assertAlmostEqual(
                sum(float(t["value"]) for t in branch["terms"]),
                float(branch["utility"]),
                places=5,
            )


if __name__ == "__main__":
    unittest.main()
