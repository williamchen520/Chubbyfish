import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from service.app import ChubbyService, ServiceError, make_server


class ServiceTest(unittest.TestCase):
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

    def test_decide_creates_session_and_routes(self):
        result = self.service.decide({"personality": "chubby_calm", "text": "你根本没用，闭嘴"})
        self.assertEqual(result["scenario"], "user_hostility")
        self.assertEqual(result["route"]["matched"], "hostility")
        self.assertIn(result["behavior"], self.service.config("chubby_calm").behaviors)
        self.assertIn("【行为姿态】", result["directive"])
        self.assertTrue(result["behavior_label"])
        self.assertTrue(result["session_id"])
        self.assertEqual(result["turn"], 0)

    def test_decide_continues_session(self):
        first = self.service.decide({"personality": "chubby_calm", "text": "你好"})
        second = self.service.decide({"session_id": first["session_id"], "text": "帮我查一下资料"})
        self.assertEqual(second["session_id"], first["session_id"])
        self.assertEqual(second["turn"], 1)
        self.assertEqual(self.service.store.count(), 1)

    def test_telemetry_is_read_only_and_text_free(self):
        first = self.service.decide({"personality": "chubby_calm", "text": "这是私密原话"})
        snapshot = self.service.telemetry({"session_id": first["session_id"]})
        self.assertEqual(snapshot["turn"], first["turn"] + 1)
        self.assertIn("valence", snapshot["affect"])
        self.assertIn("ref_arousal", snapshot["affect"])
        self.assertIn("valence", snapshot["affect_band"])
        self.assertIn("energy", snapshot["body"])
        self.assertIn("trust", snapshot["relationship"])
        self.assertNotIn("这是私密原话", json.dumps(snapshot, ensure_ascii=False))
        second = self.service.telemetry({"session_id": first["session_id"]})
        self.assertEqual(second["turn"], snapshot["turn"])

    def test_personality_mismatch_is_rejected(self):
        first = self.service.decide({"personality": "chubby_calm", "text": "你好"})
        with self.assertRaises(ServiceError) as ctx:
            self.service.decide({"session_id": first["session_id"], "personality": "chubby_warm", "text": "你好"})
        self.assertEqual(ctx.exception.status, 409)

    def test_explain_branches_sum_to_logits(self):
        first = self.service.decide({"personality": "chubby_calm", "scenario": "user_distress"})
        explanation = self.service.explain({"session_id": first["session_id"], "scenario": "user_distress"})
        self.assertEqual(len(explanation["branches"]), 8)
        for branch in explanation["branches"].values():
            self.assertAlmostEqual(
                sum(float(term["value"]) for term in branch["terms"]),
                float(branch["logit"]),
                places=4,
            )
        self.assertIn("decomposition", explanation)
        self.assertEqual(explanation["last_decision"]["sampled"], first["behavior"])

    def test_token_rotation_keeps_old_token_during_grace(self):
        root = Path(self.tmp.name)
        service = ChubbyService(
            db_path=root / "rotate.db",
            audit_path=root / "rotate_audit.jsonl",
            memory_path=root / "rotate_memory.jsonl",
            auth_token="old-token",
            token_path=root / "sidecar.token",
        )
        try:
            result = service.rotate_token(grace_hours=1)
            self.assertTrue(service.authorized("old-token"))
            self.assertTrue(service.authorized(result["token"]))
            service._previous_tokens[0]["expires_at"] = "2000-01-01T00:00:00+00:00"
            self.assertFalse(service.authorized("old-token"))
            self.assertTrue(service.authorized(result["token"]))
        finally:
            service.store.close()

    def test_rotation_is_rejected_when_auth_disabled(self):
        with self.assertRaises(ServiceError):
            self.service.rotate_token()

    def test_mlp_backend_runs_through_service(self):
        result = self.service.decide({"personality": "chubby_calm", "text": "谢谢你", "backend": "mlp"})
        self.assertEqual(result["policy"], "mlp")
        self.assertAlmostEqual(sum(result["probs"].values()), 1.0, places=5)

    def test_audit_returns_records_for_session(self):
        result = self.service.decide({"personality": "chubby_calm", "text": "晚安"})
        rows = self.service.audit(result["session_id"], limit=10)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["sampled"], result["behavior"])

    def test_feedback_reaches_audit(self):
        result = self.service.decide({
            "personality": "chubby_adaptive",
            "scenario": "user_hostility",
            "feedback": {"explicit": -1.0, "text": -0.5},
        })
        rows = self.service.audit(result["session_id"], limit=5)
        self.assertEqual(rows[0]["feedback"]["explicit"], -1.0)
        self.assertEqual(rows[0]["feedback"]["text"], -0.5)

    def test_adaptive_feedback_switches_mode(self):
        session = None
        for _ in range(20):
            result = self.service.decide({
                "session_id": session,
                "personality": "chubby_adaptive",
                "scenario": "user_hostility",
                "feedback": {"explicit": -1.0, "text": -1.0},
            })
            session = result["session_id"]
        self.assertEqual(result["mode"], "defensive")

    def test_weights_endpoint_lists_both_sets(self):
        result = self.service.weights("chubby_ab")
        self.assertEqual(result["active"], "policy")
        self.assertEqual(result["sets"]["policy"]["version"], "ab-1.5-v1")
        self.assertEqual(result["sets"]["model"]["version"], "sim-48p-v1")

    def test_decision_reports_weight_version(self):
        result = self.service.decide({
            "personality": "chubby_ab",
            "scenario": "casual_chat",
            "weights": "model",
        })
        self.assertEqual(result["weights_version"], "sim-48p-v1")

    def test_negated_like_is_negative_feedback(self):
        result = self.service.decide({
            "session_id": "pet:negation",
            "personality": "chubby_adaptive",
            "text": "我不喜欢被催",
            "auto_feedback": True,
        })
        rows = self.service.audit(result["session_id"], limit=5)
        self.assertLess(rows[0]["feedback"]["text"], 0)

    def test_synthetic_prompt_does_not_trigger_sentiment(self):
        prompt = "【你脑子里的记忆】主人说你真聪明，好棒。" + "很长" * 40
        result = self.service.decide({
            "session_id": "pet:synthetic",
            "personality": "chubby_adaptive",
            "text": prompt,
            "auto_feedback": True,
        })
        rows = self.service.audit(result["session_id"], limit=5)
        self.assertEqual(rows[0]["feedback"], {})

    def test_feedback_is_clamped_and_non_finite_is_dropped(self):
        result = self.service.decide({
            "personality": "chubby_adaptive",
            "scenario": "user_hostility",
            "feedback": {"explicit": 5.0, "text": float("nan")},
        })
        rows = self.service.audit(result["session_id"], limit=5)
        self.assertEqual(rows[0]["feedback"]["explicit"], 1.0)
        self.assertNotIn("text", rows[0]["feedback"])

    def test_directive_includes_recalled_memory(self):
        first = self.service.decide({
            "personality": "chubby_adaptive",
            "text": "我答应过帮你查资料",
            "context_summary": "我答应过帮你查资料",
        })
        second = self.service.decide({
            "session_id": first["session_id"],
            "personality": "chubby_adaptive",
            "text": "我答应过帮你查资料",
            "context_summary": "我答应过帮你查资料",
        })
        self.assertIn("【相关记忆】", second["directive"])
        self.assertIn("答应过帮你查资料", second["directive"])

    def test_missing_input_is_rejected(self):
        with self.assertRaises(ServiceError):
            self.service.decide({"personality": "chubby_calm"})

    def test_http_smoke(self):
        server = make_server(self.service, "127.0.0.1", 0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/health", timeout=5) as response:
                health = json.loads(response.read())
            self.assertTrue(health["ok"])

            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/v1/weights?personality=chubby_ab", timeout=5
            ) as response:
                weights = json.loads(response.read())
            self.assertEqual(weights["active"], "policy")
            self.assertIn("model", weights["sets"])

            body = json.dumps({"personality": "chubby_calm", "text": "谢谢你"}).encode()
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/decide",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=5) as response:
                result = json.loads(response.read())
            self.assertEqual(result["scenario"], "user_praise")
        finally:
            server.shutdown()
            server.server_close()

    def test_social_is_readable_but_disabled_by_default(self):
        got = self.service.social_get({"person_id": "person:default"})
        self.assertFalse(got["enabled"])
        self.assertEqual(got["state"]["trust"]["uncertainty"], 1.0)
        updated = self.service.social_update({
            "person_id": "person:default", "action": "observe", "satisfaction": 0.9,
        })
        self.assertFalse(updated["ok"])
        self.assertEqual(updated["reason"], "social_disabled")


if __name__ == "__main__":
    unittest.main()
