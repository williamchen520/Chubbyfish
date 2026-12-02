import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

from service import observation_bridge


class _Host(BaseHTTPRequestHandler):
    observations = [{
        "schema": "chubbyfish.observation.v1",
        "source": "sensory.face",
        "modality": "face",
        "started_at": "2026-12-02T11:00:00+08:00",
        "content": {"sensory_person_id": "p_1"},
        "consent": "explicit",
        "confidence": 0.9,
    }]
    drained = False

    def log_message(self, fmt, *args):
        return

    def _send(self, data):
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send({"observations": type(self).observations})

    def do_POST(self):
        length = int(self.headers.get("content-length", "0"))
        body = json.loads(self.rfile.read(length).decode())
        if body.get("action") == "drain":
            type(self).drained = True
            rows = type(self).observations
            type(self).observations = []
            self._send({"observations": rows})
        else:
            self._send({"ok": True})


class _Core(BaseHTTPRequestHandler):
    received = None

    def log_message(self, fmt, *args):
        return

    def do_POST(self):
        length = int(self.headers.get("content-length", "0"))
        type(self).received = json.loads(self.rfile.read(length).decode())
        body = json.dumps({
            "behavior": "probe",
            "chat_directive": "【观察】\n[face] person=p_1",
            "percepts": [{"kind": "observation", "text": "[face] person=p_1"}],
        }).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class ObservationBridgeTest(unittest.TestCase):
    def _servers(self):
        host = ThreadingHTTPServer(("127.0.0.1", 0), _Host)
        core = ThreadingHTTPServer(("127.0.0.1", 0), _Core)
        for server in (host, core):
            threading.Thread(target=server.serve_forever, daemon=True).start()
        return host, core

    def test_drain_and_decide(self):
        host, core = self._servers()
        try:
            args = SimpleNamespace(
                consent=True, dry_run=False, peek=False,
                host=f"http://127.0.0.1:{host.server_address[1]}",
                core=f"http://127.0.0.1:{core.server_address[1]}",
                session_id="s", personality="mao", text="看到谁了",
                host_token_file="", core_token_file="", full=True,
            )
            result = observation_bridge.run(args)
            self.assertTrue(result["ok"])
            self.assertEqual(result["drained"], 1)
            self.assertTrue(result["prompt_has_observations"])
            self.assertEqual(_Core.received["observations"][0]["source"], "sensory.face")
        finally:
            for server in (host, core):
                server.shutdown()
                server.server_close()

    def test_refuses_without_consent(self):
        args = SimpleNamespace(consent=False)
        with self.assertRaises(PermissionError):
            observation_bridge.run(args)


if __name__ == "__main__":
    unittest.main()
