import io
import json
import tempfile
import threading
import unittest
import http.client
from pathlib import Path

from chubbyfish.audit import AuditLogger
from service.app import (
    MAX_BODY_BYTES,
    ChubbyService,
    Handler,
    ServiceError,
    _clamp_dt,
    _clamp_intensity,
    make_server,
)
from service.store import CURRENT_SCHEMA_VERSION, SessionStore


class SecurityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.service = ChubbyService(
            db_path=root / "sessions.db",
            audit_path=root / "audit.jsonl",
            memory_path=root / "memory.jsonl",
            auth_token="",
        )

    def tearDown(self):
        self.service.store.close()
        self.tmp.cleanup()

    def test_personality_traversal_is_rejected(self):
        with self.assertRaises(ServiceError) as ctx:
            self.service.config("../behavior_codemap")
        self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(self.service.config("chubby_calm").personality_id, "chubby_calm")

    def test_body_over_limit_is_rejected(self):
        class FakeHandler:
            headers = {"Content-Length": str(MAX_BODY_BYTES + 1)}
            rfile = io.BytesIO(b"")

        handler = Handler.__new__(Handler)
        handler.headers = FakeHandler.headers
        handler.rfile = FakeHandler.rfile
        with self.assertRaises(ServiceError) as ctx:
            handler._read_json()
        self.assertEqual(ctx.exception.status, 413)

    def test_dt_and_event_intensity_are_clamped(self):
        self.assertEqual(_clamp_dt(1e9), 10.0)
        self.assertEqual(_clamp_dt(-5), 0.1)
        self.assertEqual(_clamp_dt(float("nan")), 1.0)
        self.assertEqual(_clamp_intensity(100), 2.0)
        self.assertEqual(_clamp_intensity(-1), 0.0)

    def test_audit_tail_and_rotation(self):
        path = Path(self.tmp.name) / "tail.jsonl"
        path.write_text(
            "\n".join(json.dumps({"i": i}) for i in range(200)) + "\n",
            encoding="utf-8",
        )
        rows = AuditLogger.tail(path, 5)
        self.assertEqual([row["i"] for row in rows], [195, 196, 197, 198, 199])

        old = AuditLogger.MAX_BYTES
        AuditLogger.MAX_BYTES = 80
        try:
            with AuditLogger(path, "run", "digest", "chubby_calm") as logger:
                logger.write({"i": 200})
            with AuditLogger(path, "run", "digest", "chubby_calm"):
                pass
        finally:
            AuditLogger.MAX_BYTES = old
        self.assertTrue((path.parent / "tail.jsonl.1").exists())

    def test_audit_finds_old_run_beyond_tail_window(self):
        path = Path(self.tmp.name) / "old-run.jsonl"
        rows = [{"run_id": "old", "i": i} for i in range(5)]
        rows += [{"run_id": "other", "i": i} for i in range(5000)]
        path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
        found = AuditLogger.tail_matching(
            path, 10, lambda row: row.get("run_id") == "old"
        )
        self.assertEqual(len(found), 5)
        self.assertTrue(all(row["run_id"] == "old" for row in found))

    def test_auto_feedback_requires_flag(self):
        first = self.service.decide({
            "session_id": "pet:no-flag",
            "personality": "chubby_adaptive",
            "text": "谢谢，你真聪明",
        })
        rows = self.service.audit(first["session_id"], limit=5)
        self.assertEqual(rows[0]["feedback"], {})

        second = self.service.decide({
            "session_id": "pet:with-flag",
            "personality": "chubby_adaptive",
            "text": "谢谢，你真聪明",
            "auto_feedback": True,
        })
        rows = self.service.audit(second["session_id"], limit=5)
        self.assertGreater(rows[0]["feedback"]["text"], 0)

    def test_rate_limit_per_session(self):
        root = Path(self.tmp.name) / "rate"
        service = ChubbyService(
            db_path=root / "sessions.db",
            audit_path=root / "audit.jsonl",
            memory_path=root / "memory.jsonl",
            rate_limit_per_minute=2,
            global_per_minute=100,
        )
        try:
            for _ in range(2):
                service.decide({"session_id": "rate-1", "personality": "chubby_calm", "scenario": "casual_chat"})
            with self.assertRaises(ServiceError) as ctx:
                service.decide({"session_id": "rate-1", "personality": "chubby_calm", "scenario": "casual_chat"})
            self.assertEqual(ctx.exception.status, 429)
        finally:
            service.store.close()

    def test_schema_version_is_recorded_and_forward_compatible(self):
        path = Path(self.tmp.name) / "schema.db"
        store = SessionStore(path)
        self.assertEqual(store.schema_version(), CURRENT_SCHEMA_VERSION)
        store.close()

        store = SessionStore(path)
        store._conn.execute("UPDATE meta SET value = ? WHERE key = 'schema_version'", ("99",))
        store._conn.commit()
        store.close()
        with self.assertRaises(RuntimeError):
            SessionStore(path)

    def test_audit_keeps_three_generations(self):
        path = Path(self.tmp.name) / "generations.jsonl"
        old_bytes = AuditLogger.MAX_BYTES
        old_keep = AuditLogger.KEEP_GENERATIONS
        AuditLogger.MAX_BYTES = 80
        AuditLogger.KEEP_GENERATIONS = 3
        try:
            for i in range(5):
                with AuditLogger(path, "run", "digest", "chubby_calm") as logger:
                    logger.write({"i": i})
        finally:
            AuditLogger.MAX_BYTES = old_bytes
            AuditLogger.KEEP_GENERATIONS = old_keep
        for index in (1, 2, 3):
            self.assertTrue(Path(f"{path}.{index}").exists())
        self.assertFalse(Path(f"{path}.4").exists())

    def test_audit_retention_prunes_old_rows(self):
        path = Path(self.tmp.name) / "retention.jsonl"
        path.write_text(
            json.dumps({"timestamp": "2000-01-01T00:00:00+00:00", "i": 1}) + "\n"
            + json.dumps({"timestamp": "2999-01-01T00:00:00+00:00", "i": 2}) + "\n",
            encoding="utf-8",
        )
        self.assertEqual(AuditLogger.prune(path, 30), 1)
        rows = AuditLogger.read(path)
        self.assertEqual([row["i"] for row in rows], [2])

    def test_auth_required_for_api_but_health_stays_open(self):
        root = Path(self.tmp.name) / "auth"
        service = ChubbyService(
            db_path=root / "sessions.db",
            audit_path=root / "audit.jsonl",
            memory_path=root / "memory.jsonl",
            auth_token="secret",
        )
        server = make_server(service, port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/v1/audit?limit=1")
            self.assertEqual(conn.getresponse().status, 401)
            conn.close()

            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/v1/audit?limit=1", headers={"Authorization": "Bearer secret"})
            self.assertEqual(conn.getresponse().status, 200)
            conn.close()

            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/v1/health")
            self.assertEqual(conn.getresponse().status, 200)
            conn.close()
        finally:
            server.shutdown()
            server.server_close()
            service.store.close()
            thread.join(timeout=5)

    def test_internal_error_is_redacted(self):
        original = self.service.decide

        def explode(_payload):
            raise RuntimeError("secret path C:/private")

        self.service.decide = explode
        server = make_server(self.service, port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("POST", "/v1/decide", body=b"{}", headers={"Content-Type": "application/json"})
            response = conn.getresponse()
            body = json.loads(response.read())
            self.assertEqual(response.status, 500)
            self.assertEqual(body["error"], "internal error")
            conn.close()
        finally:
            server.shutdown()
            server.server_close()
            self.service.decide = original
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
