import json
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from chubbyfish.code_sources import get_json, parse_tree, safe_extract
from service.code_curator import CodeCurator


class CodeCuratorTest(unittest.TestCase):
    def test_safe_extract_and_parse_tree(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            archive = root / "repo.zip"
            with zipfile.ZipFile(archive, "w") as handle:
                handle.writestr("pkg/pyproject.toml", '[project]\nrequires-python = ">=3.10"\n')
                handle.writestr("pkg/main.py", "import numpy as np\n")
            destination = root / "out"
            safe_extract(archive, destination, 1024 * 1024)
            self.assertTrue((destination / "pkg" / "main.py").exists())
            files = parse_tree(destination)
            self.assertEqual({item["path"] for item in files}, {"pkg/main.py", "pkg/pyproject.toml"})

    def test_zip_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            archive = root / "bad.zip"
            with zipfile.ZipFile(archive, "w") as handle:
                handle.writestr("../escape.py", "x")
            with self.assertRaises(ValueError):
                safe_extract(archive, root / "out", 1024)

    def test_curator_uses_fallback_and_ingests(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            curator = CodeCurator({
                "topics": [{"name": "HBV", "query": "HBV"}],
                "db": str(root / "code.db"),
                "work_dir": str(root / "work"),
                "max_results": 2,
            })
            try:
                with mock.patch("service.code_curator.github_search", return_value=[
                    {"identifier": "owner/repo", "size_kb": 1, "default_branch": "main"},
                ]), mock.patch("service.code_curator.zenodo_search", return_value=[]), \
                        mock.patch.object(curator, "_github_repo", return_value={"duplicate": False}):
                    result = curator.curate_topic({"name": "HBV", "query": "HBV"})
                self.assertEqual(result["ingested"], 1)
                self.assertEqual(result["planner"], "fallback")
                self.assertEqual(curator.index.stats()["code_parse_runs"], 0)
            finally:
                curator.close()

    def test_get_json_retries_429(self):
        calls = {"count": 0}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                return

            def do_GET(self):
                calls["count"] += 1
                if calls["count"] == 1:
                    self.send_response(429)
                    self.send_header("Retry-After", "0")
                    self.end_headers()
                    return
                body = json.dumps({"ok": True}).encode()
                self.send_response(200)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result = get_json(
                f"http://127.0.0.1:{server.server_address[1]}/", retry_base=0,
            )
            self.assertTrue(result["ok"])
            self.assertEqual(calls["count"], 2)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_cursor_skips_old_items(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            curator = CodeCurator({
                "topics": [{"name": "HBV", "query": "HBV"}],
                "db": str(root / "code.db"),
                "work_dir": str(root / "work"),
                "max_results": 2,
            })
            try:
                curator.index.cursor_set("github", "HBV", "2026-12-10T00:00:00Z")
                seen = []
                def fake_repo(item):
                    seen.append(item["identifier"])
                    return {"duplicate": False}
                with mock.patch("service.code_curator.github_search", return_value=[
                    {"identifier": "old", "pushed_at": "2026-12-09T00:00:00Z", "size_kb": 1},
                    {"identifier": "new", "pushed_at": "2026-12-11T00:00:00Z", "size_kb": 1},
                ]), mock.patch("service.code_curator.zenodo_search", return_value=[]),                         mock.patch.object(curator, "_github_repo", side_effect=fake_repo):
                    result = curator.curate_topic({"name": "HBV", "query": "HBV"})
                self.assertEqual(seen, ["new"])
                self.assertEqual(result["ingested"], 1)
                self.assertEqual(curator.index.cursor_get("github", "HBV"), "2026-12-11T00:00:00Z")
            finally:
                curator.close()



if __name__ == "__main__":
    unittest.main()
