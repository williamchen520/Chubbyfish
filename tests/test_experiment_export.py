import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import export_experiment  # noqa: E402


class ExperimentExportTest(unittest.TestCase):
    def test_exports_decisions_events_and_daily_panel(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            audit = root / "audit.jsonl"
            events = root / "events.jsonl"
            survey = root / "survey.csv"
            manifest = root / "manifest.json"
            out = root / "out"
            audit.write_text("\n".join([
                json.dumps({
                    "timestamp": "2026-12-01T10:00:00+08:00",
                    "run_id": "ghost-mao-v1", "personality_id": "mao",
                    "config_digest": "abc", "turn": 1, "scenario": "casual_chat",
                    "sampled": "banter", "sampled_raw": "banter",
                    "affect": {"valence": 0.2, "arousal": 0.3},
                    "affect_label": "content",
                    "adaptive": {"states": {"trust": 0.6, "rapport": 0.2, "safety": 0.7}},
                    "emotion_episodes": [{"name": "anger", "felt_intensity": 0.2}],
                    "echo": {"strength": 0.1}, "emotion_relief": [],
                    "repair": {"repaired": [], "closed": []},
                    "rumination": {"active": False},
                    "affect_drivers": [{"source": "body"}],
                }),
                json.dumps({
                    "timestamp": "2026-12-02T10:00:00+08:00",
                    "run_id": "ghost-mao-v1", "personality_id": "mao",
                    "config_digest": "abc", "turn": 2, "scenario": "user_praise",
                    "sampled": "soothe", "sampled_raw": "soothe",
                    "affect": {"valence": 0.5, "arousal": 0.4},
                    "affect_label": "content",
                    "adaptive": {"states": {"trust": 0.65, "rapport": 0.3, "safety": 0.75}},
                    "emotion_episodes": [],
                    "echo": {"strength": 0.0}, "emotion_relief": [],
                    "repair": {"repaired": [], "closed": []},
                    "rumination": {"active": False},
                    "affect_drivers": [],
                }),
            ]) + "\n", encoding="utf-8")
            events.write_text("\n".join([
                json.dumps({"ts": "2026-12-01T10:00:01+08:00", "session_id": "ghost-mao-v1",
                            "kind": "interaction", "interaction": "tap", "latency_ms": 120,
                            "behavior": "banter", "expression": "smile"}),
                json.dumps({"ts": "2026-12-02T10:00:01+08:00", "session_id": "ghost-mao-v1",
                            "kind": "idle", "latency_ms": 200, "behavior": "probe"}),
            ]) + "\n", encoding="utf-8")
            survey.write_text("date,naturalness,continuity,emotional_fit,notes\n"
                              "2026-12-01,6,5,6,ok\n", encoding="utf-8")
            manifest.write_text(json.dumps({"days": 30, "status": "pilot"}), encoding="utf-8")
            code = export_experiment.main([
                "--audit", str(audit), "--events", str(events),
                "--survey", str(survey), "--manifest", str(manifest),
                "--out", str(out),
            ])
            self.assertEqual(code, 0)
            with (out / "daily.csv").open(encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["decisions"], "1")
            self.assertEqual(rows[0]["interactions"], "1")
            self.assertEqual(rows[1]["idle"], "1")
            self.assertEqual(rows[0]["naturalness"], "6")
            summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["decisions"], 2)
            self.assertEqual(summary["config_digests"], ["abc"])


if __name__ == "__main__":
    unittest.main()
