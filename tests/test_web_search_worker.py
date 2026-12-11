import json
import os
import tempfile
import threading
import unittest
import unittest.mock
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from chubbyfish.network_observation import build
from chubbyfish.plugin_api import validate_observation
from service import web_search_worker
from service.core import ChubbyService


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

    def test_service_web_search_with_fake_key(self):
        old = os.environ.get("TEST_SEARCH_KEY")
        os.environ["TEST_SEARCH_KEY"] = "fake"
        try:
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                service = ChubbyService(
                    db_path=root / "sessions.db",
                    audit_path=root / "audit.jsonl",
                    memory_path=root / "memory.jsonl",
                    auth_token="",
                )
                with unittest.mock.patch.object(web_search_worker, "search", return_value=[
                    {"title": "DeepSeek", "url": "https://example.test", "snippet": "official"},
                ]):
                    result = service.web_search({
                        "query": "DeepSeek", "provider": "brave",
                        "api_key_env": "TEST_SEARCH_KEY",
                    })
                self.assertTrue(result["ok"])
                self.assertEqual(result["observation"]["source"], "network.search")
                self.assertEqual(result["count"], 1)
                service.store.close()
        finally:
            if old is None:
                os.environ.pop("TEST_SEARCH_KEY", None)
            else:
                os.environ["TEST_SEARCH_KEY"] = old


    def test_service_web_search_key_file(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            key_file = root / "search.key"
            key_file.write_text("fake-from-file\n", encoding="utf-8")
            service = ChubbyService(
                db_path=root / "sessions.db",
                audit_path=root / "audit.jsonl",
                memory_path=root / "memory.jsonl",
                auth_token="",
            )
            with unittest.mock.patch.object(web_search_worker, "search", return_value=[]) as search:
                result = service.web_search({
                    "query": "DeepSeek", "provider": "brave",
                    "api_key_file": str(key_file),
                })
            self.assertTrue(result["ok"])
            self.assertEqual(search.call_args.args[2], "fake-from-file")
            service.store.close()



if __name__ == "__main__":
    unittest.main()
