import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from chubbyfish.observation_client import ObservationClient
from service.core import ChubbyService


OBS = {
    "schema": "chubbyfish.observation.v1",
    "source": "sensory.face",
    "modality": "face",
    "started_at": "2026-12-02T11:00:00+08:00",
    "content": {"sensory_person_id": "p_live"},
    "person_claim": {"person_id": "p_live", "confidence": 0.9, "unknown": False},
    "consent": "explicit",
    "confidence": 0.9,
}


class _Host(BaseHTTPRequestHandler):
    seen_auth = ""

    def log_message(self, fmt, *args):
        return

    def do_POST(self):
        length = int(self.headers.get("content-length", "0"))
        type(self).seen_auth = self.headers.get("authorization", "")
        self.rfile.read(length)
        body = json.dumps({"observations": [OBS]}).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class ObservationClientTest(unittest.TestCase):
    def test_drain_and_fail_open(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _Host)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            client = ObservationClient(f"http://127.0.0.1:{port}", token="secret")
            rows = client.drain("s")
            self.assertEqual(rows[0]["source"], "sensory.face")
            self.assertEqual(_Host.seen_auth, "Bearer secret")
            self.assertFalse(client.status()["last_error"])
        finally:
            server.shutdown()
            server.server_close()
        dead = ObservationClient("http://127.0.0.1:1", timeout_s=0.2)
        self.assertEqual(dead.drain("s"), [])
        self.assertTrue(dead.status()["last_error"])

    def test_service_auto_drains_host(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _Host)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            service = ChubbyService(
                db_path=root / "s.db", audit_path=root / "audit.jsonl",
                memory_path=root / "memory.jsonl",
                observation_host=f"http://127.0.0.1:{port}",
                observation_token="secret", observation_timeout_s=2,
            )
            try:
                result = service.decide({
                    "session_id": "auto", "personality": "mao", "text": "你看到谁了",
                })
                self.assertTrue(result["perception_loop"]["enabled"])
                self.assertEqual(result["observations"][0]["source"], "sensory.face")
                self.assertIn("【观察】", result["chat_directive"])
            finally:
                service.store.close()
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    unittest.main()
