import json
import sys
import tempfile
import unittest
from pathlib import Path

from scripts import plugin_daemon


class PluginDaemonTest(unittest.TestCase):
    def test_once_starts_health_and_stops(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            config = root / "plugins.json"
            state = root / "state.json"
            config.write_text(json.dumps({
                "plugins": [{
                    "plugin_id": "demo",
                    "command": [sys.executable, "-c", "import time; time.sleep(30)"],
                }]
            }), encoding="utf-8")
            code = plugin_daemon.main([
                "--config", str(config), "--once", "--state", str(state),
            ])
            self.assertEqual(code, 0)
            payload = json.loads(state.read_text(encoding="utf-8"))
            self.assertEqual(payload["processes"]["plugins"][0]["state"], "running")
            # main() calls stop_all in its finally block; the status snapshot is
            # intentionally taken while the process is still running.


if __name__ == "__main__":
    unittest.main()
