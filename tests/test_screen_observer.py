import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integrations" / "screen_observer"))
import screen_observer  # noqa: E402


class ScreenObserverTest(unittest.TestCase):
    def test_observation_is_structured_and_ttl_bounded(self):
        row = screen_observer.build_observation("Code", "engine.py")
        self.assertEqual(row["app"], "Code")
        self.assertEqual(row["title"], "engine.py")
        self.assertEqual(row["kind"], "active_window")
        self.assertEqual(row["consent"], "explicit")
        self.assertLessEqual(row["ttl_seconds"], 120)

    def test_ocr_command_marks_observation_as_ocr(self):
        command = f'"{sys.executable}" -c "print(\'hello screen\')"'
        text = screen_observer.run_ocr("unused.png", command)
        row = screen_observer.build_observation("Code", "engine.py", text)
        self.assertEqual(row["kind"], "ocr")
        self.assertIn("hello screen", row["text"])
        self.assertEqual(row["consent"], "explicit")

    def test_refuses_without_explicit_consent(self):
        self.assertEqual(screen_observer.main(["--session-id", "s"]), 2)


if __name__ == "__main__":
    unittest.main()
