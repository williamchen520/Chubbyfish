import tempfile
import unittest
from pathlib import Path


class UserModelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        from service.core import ChubbyService
        self.service = ChubbyService(
            db_path=root / "sessions.db",
            audit_path=root / "audit.jsonl",
            memory_path=root / "memory.jsonl",
            rate_limit_per_minute=0,
            global_per_minute=0,
            auth_token="test-token",
        )

    def tearDown(self):
        self.service.store.close()
        self.tmp.cleanup()

    def test_stated_and_inferred_are_separate(self):
        self.service.user_update({
            "personality": "mao", "user_id": "u1",
            "patch": {"preferences": ["喜欢安静"]},
            "source": "stated", "confidence": 0.95,
        })
        self.service.user_update({
            "personality": "mao", "user_id": "u1",
            "patch": {"beliefs": ["今天可能很累"]},
            "source": "inferred", "confidence": 0.6,
        })
        data = self.service.user_get({"personality": "mao", "user_id": "u1"})
        summary = data["summary"]
        self.assertIn("偏好：喜欢安静", summary)
        self.assertIn("推测", summary)
        self.assertIn("60%", summary)

    def test_user_model_persists_and_is_keyed_by_user(self):
        self.service.user_update({
            "personality": "mao", "user_id": "u1",
            "patch": {"facts": ["在写论文"]}, "source": "stated",
        })
        self.service.user_update({
            "personality": "mao", "user_id": "u2",
            "patch": {"facts": ["在做设计"]}, "source": "stated",
        })
        self.assertIn("写论文", self.service.user_get({"personality": "mao", "user_id": "u1"})["summary"])
        self.assertNotIn("写论文", self.service.user_get({"personality": "mao", "user_id": "u2"})["summary"])

    def test_identity_slots_are_extracted_from_chat(self):
        first = self.service.decide({
            "personality": "mao", "user_id": "identity-user",
            "session_id": "identity-session",
            "text": "记住，你从现在开始叫小鱼",
        })
        self.assertTrue(first["self_model"]["identity"]["name"])
        second = self.service.decide({
            "personality": "mao", "user_id": "identity-user",
            "session_id": "identity-session",
            "text": "我叫阿澈",
        })
        self.assertTrue(second["user_model"]["identity"]["name"])
        self.assertEqual(
            self.service.self_get({"personality": "mao"})["self_model"]["identity"]["name"],
            "小鱼",
        )
        self.assertEqual(
            self.service.user_get({"personality": "mao", "user_id": "identity-user"})
            ["user_model"]["identity"]["name"],
            "阿澈",
        )

    def test_emotional_stance_is_stored_on_user_model(self):
        self.service.decide({
            "personality": "mao", "user_id": "u-stance",
            "text": "你根本没用",
            "events": [{"type": "user_hostility", "intensity": 1.0}],
        })
        data = self.service.user_get({"personality": "mao", "user_id": "u-stance"})
        stance = data["user_model"]["emotional_stance"]
        self.assertEqual(stance["tone"], "guarded")
        self.assertTrue(stance["unresolved"])
        self.assertTrue(stance["unresolved"][0]["memory_id"])
        self.assertIn("u-stance", data["summary"])
        knots = [
            row for rows in self.service.memory._cache.values() for row in rows
            if row.get("kind") == "emotion_knot"
        ]
        self.assertTrue(knots)

    def test_negative_low_intensity_still_guards(self):
        from chubbyfish import user_model
        model = user_model.empty("mao", "u-low")
        updated = user_model.apply_emotional_stance(model, [{
            "name": "anger", "object": "user", "cause": "x", "felt_intensity": 0.05,
        }])
        self.assertEqual(updated["emotional_stance"]["tone"], "guarded")

    def test_user_model_reaches_prompt_and_result(self):
        self.service.user_update({
            "personality": "mao", "user_id": "u-prompt",
            "patch": {"facts": ["喜欢猫"]}, "source": "stated",
        })
        result = self.service.decide({
            "personality": "mao", "user_id": "u-prompt", "text": "你好",
        })
        self.assertEqual(result["user_id"], "u-prompt")
        self.assertIn("喜欢猫", result["user_model"]["facts"][0]["text"])
        self.assertIn("【关于你】", result["chat_directive"])
        self.assertIn("【关于你】", result["directive"])


if __name__ == "__main__":
    unittest.main()
