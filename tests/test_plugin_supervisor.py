import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from chubbyfish.plugin_api import validate_observation
from chubbyfish.plugin_supervisor import CircuitBreaker, PluginEndpoint, PluginSupervisor


def observation():
    return {
        "schema": "chubbyfish.observation.v1",
        "source": "perception.audio",
        "modality": "audio",
        "started_at": "2026-12-02T11:00:00+08:00",
        "content": {"transcript": "你好"},
        "consent": "explicit",
        "confidence": 0.8,
    }


class _PluginHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _send(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"ok": True, "name": "fake"})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("content-length", "0"))
        self.rfile.read(length)
        self._send(200, {"ok": True, "received": True})


class SupervisorTest(unittest.TestCase):
    def test_circuit_breaker_open_and_half_open(self):
        breaker = CircuitBreaker(failure_threshold=2, cooldown_seconds=10)
        self.assertTrue(breaker.allow(now=0))
        breaker.failure(now=1)
        self.assertEqual(breaker.state, "closed")
        breaker.failure(now=2)
        self.assertEqual(breaker.state, "open")
        self.assertFalse(breaker.allow(now=3))
        self.assertTrue(breaker.allow(now=20))
        self.assertEqual(breaker.state, "half-open")
        breaker.success()
        self.assertEqual(breaker.state, "closed")

    def test_health_forward_and_audit(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _PluginHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        with tempfile.TemporaryDirectory() as td:
            audit = Path(td) / "supervisor.jsonl"
            endpoint = PluginEndpoint.from_dict({
                "plugin_id": "perception.audio",
                "base_url": f"http://127.0.0.1:{port}",
                "timeout_s": 2,
            })
            supervisor = PluginSupervisor({"perception.audio": endpoint}, audit_path=audit)
            health = supervisor.health("perception.audio")
            self.assertTrue(health["ok"])
            sent = supervisor.forward("perception.audio", "s", observation())
            self.assertTrue(sent["ok"])
            lines = audit.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            self.assertEqual(json.loads(lines[0])["action"], "health")
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    def test_unreachable_endpoint_opens_circuit(self):
        endpoint = PluginEndpoint.from_dict({
            "plugin_id": "perception.dead",
            "base_url": "http://127.0.0.1:1",
            "timeout_s": 0.2,
        })
        supervisor = PluginSupervisor({"perception.dead": endpoint})
        for _ in range(3):
            self.assertFalse(supervisor.health("perception.dead")["ok"])
        blocked = supervisor.health("perception.dead")
        self.assertEqual(blocked["error"], "circuit_open")

    def test_endpoint_rejects_non_local(self):
        with self.assertRaises(ValueError):
            PluginEndpoint.from_dict({"plugin_id": "x", "base_url": "http://example.com"})


if __name__ == "__main__":
    unittest.main()
