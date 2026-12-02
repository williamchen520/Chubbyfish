import unittest

from integrations.monitor.telemetry import alerts, flatten


class TelemetryMonitorTest(unittest.TestCase):
    def test_flatten_and_alerts(self):
        snapshot = {
            "affect": {"valence": -0.9, "arousal": 0.2},
            "body": {"energy": 0.1, "sleep_debt": 0.9},
            "relationship": {"trust": 0.1},
        }
        values = flatten(snapshot)
        self.assertEqual(values["affect.valence"], -0.9)
        keys = {row["key"] for row in alerts(snapshot)}
        self.assertIn("affect.valence", keys)
        self.assertIn("body.energy", keys)
        self.assertIn("body.sleep_debt", keys)
        self.assertIn("relationship.trust", keys)

    def test_normal_snapshot_has_no_alerts(self):
        snapshot = {
            "affect": {"valence": 0.0, "arousal": 0.3},
            "body": {"energy": 0.6, "sleep_debt": 0.2},
            "relationship": {"trust": 0.5, "affection": 0.5, "patience": 0.7},
        }
        self.assertEqual(alerts(snapshot), [])


if __name__ == "__main__":
    unittest.main()
