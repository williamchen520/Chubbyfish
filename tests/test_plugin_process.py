import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from chubbyfish.plugin_process import PluginProcessManager, ProcessSpec
from chubbyfish.plugin_sandbox import supported as sandbox_supported
from chubbyfish.plugin_registry import ManifestWatcher


class _Health(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def do_GET(self):
        body = b'{"ok": true}'
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class PluginProcessTest(unittest.TestCase):
    def test_spec_rejects_nonlocal_health_and_unknown_permissions(self):
        with self.assertRaises(ValueError):
            ProcessSpec.from_dict({
                "plugin_id": "x", "command": [sys.executable, "-c", "pass"],
                "health_url": "http://example.com/health",
            })
        with self.assertRaises(ValueError):
            ProcessSpec.from_dict({
                "plugin_id": "x", "command": [sys.executable, "-c", "pass"],
                "permissions": ["root"],
            })

    def test_start_health_and_stop(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _Health)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        port = server.server_address[1]
        try:
            spec = ProcessSpec.from_dict({
                "plugin_id": "demo",
                "command": [sys.executable, "-c", "import time; time.sleep(30)"],
                "health_url": f"http://127.0.0.1:{port}/health",
                "permissions": ["screen"],
            })
            manager = PluginProcessManager({"demo": spec})
            started = manager.start("demo")
            self.assertTrue(started["ok"])
            self.assertEqual(manager.status("demo")["plugins"][0]["state"], "running")
            self.assertTrue(manager.health("demo")["ok"])
            stopped = manager.stop("demo")
            self.assertTrue(stopped["ok"])
            self.assertEqual(manager.status("demo")["plugins"][0]["state"], "stopped")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    @unittest.skipUnless(sandbox_supported(), "Windows Job Objects only")
    def test_sandboxed_process_is_contained(self):
        spec = ProcessSpec.from_dict({
            "plugin_id": "sandbox-demo",
            "command": [sys.executable, "-c", "import time; time.sleep(30)"],
        })
        manager = PluginProcessManager({"sandbox-demo": spec}, sandbox=True,
                                       memory_mb=256, max_processes=2)
        started = manager.start("sandbox-demo")
        self.assertTrue(started["ok"])
        self.assertTrue(started["sandbox"])
        self.assertTrue(manager.status("sandbox-demo")["plugins"][0]["sandbox"])
        self.assertTrue(manager.stop("sandbox-demo")["ok"])

    def test_manifest_hot_reload(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            manifest = root / "audio.json"
            base = {
                "plugin_id": "perception.audio",
                "version": "0.1.0",
                "capabilities": ["audio.capture"],
                "permissions": ["microphone"],
                "emits": "chubbyfish.observation.v1",
            }
            manifest.write_text(json.dumps(base), encoding="utf-8")
            watcher = ManifestWatcher(root)
            self.assertFalse(watcher.changed())
            registry = watcher.reload()
            self.assertEqual(len(registry.list()), 1)
            manifest.write_text(json.dumps({**base, "version": "0.2.0"}), encoding="utf-8")
            self.assertTrue(watcher.changed())
            registry = watcher.reload()
            self.assertEqual(registry.get("perception.audio")["version"], "0.2.0")


if __name__ == "__main__":
    unittest.main()
