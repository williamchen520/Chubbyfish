import json
import tempfile
import unittest
from pathlib import Path

from chubbyfish.config import ConfigError, contracts_dir, derive_traits_from_ocean, load_config
from chubbyfish.schema import validate

CONTRACTS = contracts_dir()


class ConfigTest(unittest.TestCase):
    def test_all_shipped_personalities_load(self):
        for name in ("chubby_calm", "chubby_warm", "chubby_sharp"):
            cfg = load_config(CONTRACTS / "personalities" / f"{name}.json")
            self.assertEqual(cfg.personality_id, name)
            self.assertEqual(len(cfg.behaviors), 8)
            self.assertEqual(len(cfg.scenario_ids), 8)
            traits = cfg.initial_traits()
            self.assertEqual(set(traits), {"prudence", "tact", "inquiry", "liveliness", "empathy"})
            for value in traits.values():
                self.assertGreaterEqual(value, 0.0)
                self.assertLessEqual(value, 1.0)

    def test_ocean_derivation_is_convex_and_bounded(self):
        cfg = load_config(CONTRACTS / "personalities" / "chubby_warm.json")
        traits = cfg.initial_traits()
        self.assertAlmostEqual(traits["tact"], 0.78, places=3)
        self.assertAlmostEqual(traits["empathy"], 0.783, places=3)
        derived = derive_traits_from_ocean(cfg.ocean, cfg.raw["ocean_to_cf5"])
        for key, value in derived.items():
            self.assertTrue(0.0 <= value <= 1.0, key)

    def test_overrides_are_applied(self):
        calm = load_config(CONTRACTS / "personalities" / "chubby_calm.json")
        sharp = load_config(CONTRACTS / "personalities" / "chubby_sharp.json")
        self.assertEqual(calm.sampling["temperature"], 1.0)
        self.assertEqual(sharp.sampling["temperature"], 0.85)
        self.assertEqual(sharp.affect_cfg["half_life_turns"]["valence"], 4.0)
        self.assertEqual(sharp.affect_cfg["half_life_turns"]["arousal"], 2.0)

    def test_config_digest_is_stable_and_content_sensitive(self):
        a = load_config(CONTRACTS / "personalities" / "chubby_calm.json")
        b = load_config(CONTRACTS / "personalities" / "chubby_calm.json")
        c = load_config(CONTRACTS / "personalities" / "chubby_sharp.json")
        self.assertEqual(a.digest, b.digest)
        self.assertNotEqual(a.digest, c.digest)

    def test_out_of_bounds_baseline_is_rejected(self):
        src = json.loads((CONTRACTS / "personalities" / "chubby_calm.json").read_text(encoding="utf-8"))
        src["traits"]["prudence"] = 0.99  # bound is [0.62, 0.95]
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "bad.json"
            path.write_text(json.dumps(src), encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_config(path)

    def test_type_error_is_caught_by_schema(self):
        src = json.loads((CONTRACTS / "personalities" / "chubby_calm.json").read_text(encoding="utf-8"))
        src["overrides"] = {"sampling": {"temperature": "hot"}}
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "bad.json"
            path.write_text(json.dumps(src), encoding="utf-8")
            with self.assertRaises(ConfigError) as ctx:
                load_config(path)
            self.assertIn("schema", str(ctx.exception).lower())

    def test_schema_rejects_negative_probability_floor(self):
        schema = json.loads((CONTRACTS / "config.schema.json").read_text(encoding="utf-8"))
        cfg = load_config(CONTRACTS / "personalities" / "chubby_calm.json").raw
        cfg["sampling"]["prob_floor"] = -0.1
        errors = validate(cfg, schema)
        self.assertTrue(any("prob_floor" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main()
