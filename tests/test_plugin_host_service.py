import json
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

from service.plugin_host import ObservationQueue, PluginHostState, make_server


def obs():
    return {
        "schema": "chubbyfish.observation.v1",
        "source": "perception.audio",
        "modality": "audio",
        "started_at": "2026-12-02T11:00:00+08:00",
        "content": {"transcript": "你好"},
        "consent": "explicit",
        "confidence": 0.8,
    }


class PluginHostServiceTest(unittest.TestCase):
    def test_queue_ttl_and_drain(self):
        queue = ObservationQueue(ttl_seconds=0.05)
        queue.put("s", obs())
        self.assertEqual(len(queue.get("s")), 1)
        time.sleep(0.08)
        self.assertEqual(queue.get("s"), [])
        queue.put("s", obs())
        self.assertEqual(len(queue.drain("s")), 1)
        self.assertEqual(queue.drain("s"), [])

    def test_http_push_get_drain_and_auth(self):
        state = PluginHostState()
        server = make_server("127.0.0.1", 0, state, token="secret")
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{port}"

        def call(path, body=None, token="secret"):
            data = None if body is None else json.dumps(body).encode()
            headers = {"content-type": "application/json"}
            if token:
                headers["authorization"] = "Bearer " + token
            request = urllib.request.Request(
                base + path, data=data, headers=headers,
                method="POST" if body is not None else "GET",
            )
            with urllib.request.urlopen(request, timeout=5) as response:
                return json.loads(response.read().decode())

        try:
            pushed = call("/v1/observations", {"session_id": "s", "observation": obs()})
            self.assertTrue(pushed["ok"])
            got = call("/v1/observations?session_id=s")
            self.assertEqual(len(got["observations"]), 1)
            drained = call("/v1/observations", {"session_id": "s", "action": "drain"})
            self.assertEqual(len(drained["observations"]), 1)
            self.assertEqual(call("/health")["mode"], "out-of-process")
            with self.assertRaises(urllib.error.HTTPError):
                call("/v1/observations", {"session_id": "s", "observation": obs()}, token="")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
