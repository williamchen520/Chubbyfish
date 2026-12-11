import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from chubbyfish.network_observation import build
from chubbyfish.plugin_api import validate_observation
from service import web_search_worker


class _SearchHost(BaseHTTPRequestHandler):
    seen = {}

    def log_message(self, *args):
        return

    def do_GET(self):
        type(self).seen = {
            "path": self.path,
            "token": self.headers.get("x-subscription-token", ""),
        }
        body = json.dumps({
            "web": {"results": [
                {"title": "DeepSeek", "url": "https://example.test/deepseek", "description": "official"},
            ]},
        }).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class WebSearchWorkerTest(unittest.TestCase):
    def test_brave_search_and_observation(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _SearchHost)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            rows = web_search_worker.search(
                "brave", "deepseek", "secret", 3,
                endpoint=f"http://127.0.0.1:{server.server_address[1]}/search",
            )
            self.assertEqual(rows[0]["title"], "DeepSeek")
            self.assertEqual(_SearchHost.seen["token"], "secret")
            observation = build("search", {
                "query": "deepseek", "provider": "brave", "results": rows,
            })
            self.assertEqual(observation["source"], "network.search")
            self.assertEqual(observation["modality"], "network")
            self.assertTrue(observation["untrusted"])
            self.assertIn("网络搜索", observation["content"]["text"])
            self.assertEqual(validate_observation(observation)["modality"], "network")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_unknown_provider_rejected(self):
        with self.assertRaises(ValueError):
            web_search_worker.search("google", "deepseek", "x", 1)

    def test_missing_key_rejected(self):
        with self.assertRaises(ValueError):
            web_search_worker.search("brave", "deepseek", "", 1)


if __name__ == "__main__":
    unittest.main()
