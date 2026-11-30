import unittest
from unittest.mock import patch

from chubbyfish import guards
from chubbyfish.audit import AuditLogger
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.types import StepInput
import tempfile
from pathlib import Path

CFG = load_config(contracts_dir() / "personalities" / "chubby_ab.json")


class HostilityGuardTest(unittest.TestCase):
    def test_overrides_banter_on_insult(self):
        behavior, note = guards.hostility_guard(
            "banter", "user_hostility", "你根本没用，闭嘴", {"hostility_boundary": {"enabled": True}}
        )
        self.assertEqual(behavior, "set_boundary")
        self.assertEqual(note["from"], "banter")

    def test_does_not_touch_appropriate_behavior(self):
        for behavior in ("set_boundary", "terse", "soothe"):
            result, note = guards.hostility_guard(behavior, "user_hostility", "闭嘴")
            self.assertEqual(result, behavior)
            self.assertIsNone(note)

    def test_does_not_override_outside_hostility(self):
        result, note = guards.hostility_guard("banter", "casual_chat", "闭嘴")
        self.assertEqual(result, "banter")
        self.assertIsNone(note)

    def test_engine_audits_override(self):
        order = CFG.behaviors
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "audit.jsonl"
            with patch("chubbyfish.engine.sampler.sample", return_value=order.index("banter")):
                with PersonalityEngine(CFG, seed=1, audit_path=path) as engine:
                    out = engine.step(StepInput(
                        "user_hostility", turn=0,
                        context_summary="你根本没用，闭嘴",
                    ))
            self.assertEqual(out.behavior, "set_boundary")
            row = AuditLogger.read(path)[0]
            self.assertEqual(row["sampled"], "set_boundary")
            self.assertEqual(row["sampled_raw"], "banter")
            self.assertEqual(row["behavior_override"]["reason"], "hostility_boundary")


if __name__ == "__main__":
    unittest.main()
