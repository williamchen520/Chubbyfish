import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integrations" / "screen_observer"))
import look_once  # noqa: E402


class LookOnceTest(unittest.TestCase):
    def test_no_request_means_no_observation(self):
        calls = []

        def decide(text):
            calls.append(text)
            return {"perception_request": None}

        def observe():
            raise AssertionError("observer must not run")

        result = look_once.run_cycle("今天有点累", decide, observe)
        self.assertFalse(result["looked"])
        self.assertEqual(calls, ["今天有点累"])

    def test_request_observes_once_then_redecides(self):
        calls = []
        observations = []

        def decide(text):
            calls.append(text)
            if len(calls) == 1:
                return {"perception_request": {"action": "observe"}}
            return {"perception_request": None, "behavior": "probe"}

        def observe():
            observations.append(True)
            return {"observation": {"app": "Code"}, "result": {"ok": True}}

        result = look_once.run_cycle("看看这个", decide, observe)
        self.assertTrue(result["looked"])
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(observations), 1)
        self.assertEqual(result["decision"]["behavior"], "probe")


if __name__ == "__main__":
    unittest.main()
