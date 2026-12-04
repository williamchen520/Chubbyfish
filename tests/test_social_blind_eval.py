import json
import tempfile
import unittest
from pathlib import Path

from experiments.social_blind_eval import (
    analyze, build_packet, load_turns, write_packet, write_scores_template,
)


class SocialBlindEvalTest(unittest.TestCase):
    def test_packet_hides_condition(self):
        packet, key = build_packet(["A1", "A2"], ["B1", "B2"], seed=3)
        self.assertEqual(len(packet), 2)
        blob = json.dumps(packet, ensure_ascii=False)
        self.assertNotIn("social_off", blob)
        self.assertNotIn("social_on", blob)
        self.assertEqual({row["pair"] for row in key}, {1, 2})

    def test_jsonl_loader_and_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.jsonl").write_text(
                "\n".join(json.dumps({"text": x}) for x in ["A1", "A2"]),
                encoding="utf-8",
            )
            self.assertEqual(load_turns(root / "a.jsonl"), ["A1", "A2"])
            packet, _ = build_packet(["A1"], ["B1"])
            write_packet(packet, root / "packet.md")
            write_scores_template(packet, root / "scores.csv")
            self.assertIn("Pair 1", (root / "packet.md").read_text(encoding="utf-8"))
            self.assertIn("naturalness", (root / "scores.csv").read_text(encoding="utf-8"))

    def test_analysis_pass_requires_no_modelled_increase(self):
        key = [{"pair": 1, "first": "social_on", "second": "social_off"}]
        scores = [
            {"rater": "r1", "pair": 1, "which": "first",
             "naturalness": 4, "continuity": 4, "modelled_feeling": 2},
            {"rater": "r1", "pair": 1, "which": "second",
             "naturalness": 3, "continuity": 3, "modelled_feeling": 2},
        ]
        result = analyze(scores, key)
        self.assertTrue(result["passed"])
        self.assertFalse(result["kill"])

    def test_analysis_kill_when_modelled_rises_without_gain(self):
        key = [{"pair": 1, "first": "social_on", "second": "social_off"}]
        scores = [
            {"rater": "r1", "pair": 1, "which": "first",
             "naturalness": 3, "continuity": 3, "modelled_feeling": 5},
            {"rater": "r1", "pair": 1, "which": "second",
             "naturalness": 3, "continuity": 3, "modelled_feeling": 2},
        ]
        result = analyze(scores, key)
        self.assertFalse(result["passed"])
        self.assertTrue(result["kill"])


if __name__ == "__main__":
    unittest.main()
