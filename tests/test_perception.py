import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from chubbyfish import attention, perception
from chubbyfish.prompting import select_observation_lines
from service.core import ChubbyService


class PerceptionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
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

    def test_redaction_consent_and_ttl(self):
        row = perception.normalize({
            "app": "Code", "title": "engine.py",
            "text": "token=sk-abcdefghijklmnop",
            "consent": "explicit", "ttl_seconds": 60,
        })
        self.assertIn("[REDACTED]", row["text"])
        with self.assertRaises(ValueError):
            perception.normalize({"app": "Code", "consent": "implicit"})
        old = (datetime.now(timezone.utc) - timedelta(seconds=120)).isoformat(timespec="seconds")
        self.assertEqual(perception.active([{**row, "captured_at": old}]), [])

    def test_plugin_registry_is_exposed(self):
        payload = self.service.plugins_list()
        self.assertEqual(payload["plugins"], [])
        self.assertEqual(payload["host"]["mode"], "in-process")

    def test_plugin_observation_reaches_percepts(self):
        result = self.service.decide({
            "session_id": "plugin-session", "personality": "mao",
            "text": "你听到了什么",
            "observations": [{
                "schema": "chubbyfish.observation.v1",
                "source": "perception.audio",
                "modality": "audio",
                "started_at": "2026-12-02T11:00:00+08:00",
                "content": {"transcript": "你好"},
                "consent": "explicit",
                "confidence": 0.8,
                "salience_hint": 0.8,
            }],
        })
        self.assertEqual(result["observations"][0]["source"], "perception.audio")
        self.assertTrue(any(row.get("kind") == "observation" for row in result["percepts"]))
        self.assertIn("[audio] 你好", result["chat_directive"])

    def test_stimulus_class_filters_attention(self):
        result = self.service.decide({
            "session_id": "stimulus-session", "personality": "mao", "text": "你好",
            "observations": [
                {"schema": "chubbyfish.observation.v1", "source": "bilibili", "modality": "text",
                 "started_at": "2026-12-02T11:00:00+08:00", "content": {"text": "B站台词"},
                 "consent": "explicit", "salience_hint": 1.0, "stimulus_class": "third_party"},
                {"schema": "chubbyfish.observation.v1", "source": "mic", "modality": "audio",
                 "started_at": "2026-12-02T11:00:00+08:00", "content": {"text": "旁边的声音"},
                 "consent": "explicit", "salience_hint": 1.0, "stimulus_class": "user_ambient"},
                {"schema": "chubbyfish.observation.v1", "source": "tts", "modality": "audio",
                 "started_at": "2026-12-02T11:00:00+08:00", "content": {"text": "自己的声音"},
                 "consent": "explicit", "salience_hint": 1.0, "stimulus_class": "self_output"},
            ],
        })
        directive = result["chat_directive"]
        self.assertIn("B站台词", directive)
        self.assertIn("【观察边界】", directive)
        self.assertNotIn("旁边的声音", directive)
        self.assertNotIn("自己的声音", directive)

    def test_observation_dedupe_and_third_party_cap(self):
        rows = [
            {"kind": "observation", "stimulus_class": "third_party", "salience": 1.0, "text": "同一条"},
            {"kind": "observation", "stimulus_class": "third_party", "salience": 1.0, "text": "同一条"},
            {"kind": "observation", "stimulus_class": "third_party", "salience": 1.0, "text": "另一条"},
            {"kind": "observation", "stimulus_class": "user_direct", "salience": 1.0, "text": "用户直接说"},
        ]
        selected = select_observation_lines(rows)
        self.assertEqual(selected, ["用户直接说"])

    def test_third_party_digest(self):
        rows = [
            {"kind": "observation", "stimulus_class": "third_party", "salience": 1.0, "text": "[text] A"},
            {"kind": "observation", "stimulus_class": "third_party", "salience": 1.0, "text": "[text] B"},
        ]
        selected = select_observation_lines(rows)
        self.assertEqual(len(selected), 1)
        self.assertIn("2 条外部内容", selected[0])
        self.assertIn("A", selected[0])

    def test_urgency_orders_same_class(self):
        rows = [
            {"kind": "observation", "stimulus_class": "tool_result", "salience": 1.0,
             "urgency": 0.1, "text": "低紧急"},
            {"kind": "observation", "stimulus_class": "tool_result", "salience": 1.0,
             "urgency": 0.9, "text": "高紧急"},
        ]
        self.assertEqual(select_observation_lines(rows)[0], "高紧急")

    def test_cross_source_dedupe_and_novelty(self):
        same = [
            {"kind": "observation", "stimulus_class": "third_party", "salience": 1.0,
             "source": "bilibili", "text": "[text] 同一句"},
            {"kind": "observation", "stimulus_class": "third_party", "salience": 1.0,
             "source": "system_audio", "text": "[text] 同一句"},
            {"kind": "observation", "stimulus_class": "third_party", "salience": 1.0,
             "source": "bilibili", "text": "[text] 另一句"},
        ]
        selected = select_observation_lines(same)
        self.assertEqual(len(selected), 1)
        self.assertIn("2 条外部内容", selected[0])

        novelty = [
            {"kind": "observation", "stimulus_class": "tool_result", "salience": 1.0,
             "urgency": 0.5, "novelty": 0.1, "text": "旧"},
            {"kind": "observation", "stimulus_class": "tool_result", "salience": 1.0,
             "urgency": 0.5, "novelty": 0.9, "text": "新"},
        ]
        self.assertEqual(select_observation_lines(novelty)[0], "新")

    def test_near_duplicate_third_party_is_removed(self):
        rows = [
            {"kind": "observation", "stimulus_class": "third_party", "salience": 1.0, "text": "[text] 今天天气很好"},
            {"kind": "observation", "stimulus_class": "third_party", "salience": 1.0, "text": "[text] 今天天气很好啊"},
        ]
        selected = select_observation_lines(rows)
        self.assertEqual(len(selected), 1)

    def test_explicit_look_request_is_one_shot(self):
        self.assertEqual(perception.request_from_text("看看这个")["action"], "observe")
        self.assertEqual(perception.request_from_text("帮我看一下屏幕")["action"], "observe")
        self.assertIsNone(perception.request_from_text("你能看屏幕吗"))
        self.assertIsNone(perception.request_from_text("不要看屏幕"))
        result = self.service.decide({
            "session_id": "look-session", "personality": "mao", "text": "看看这个",
        })
        self.assertEqual(result["perception_request"]["action"], "observe")
        self.assertIsNone(self.service.decide({
            "session_id": "look-session", "personality": "mao", "text": "今天有点累",
        })["perception_request"])

    def test_screen_reaches_attention_and_prompt(self):
        self.service.perception_update({
            "session_id": "screen-session",
            "observation": {
                "app": "Code", "title": "engine.py",
                "text": "Traceback KeyError", "consent": "explicit",
            },
        })
        candidates = attention.candidates(percepts=self.service.perception_get({
            "session_id": "screen-session",
        })["percepts"])
        self.assertIn("screen", [row["kind"] for row in candidates])
        result = self.service.decide({
            "session_id": "screen-session", "personality": "mao", "text": "看看这个",
        })
        self.assertIn("【屏幕】", result["chat_directive"])
        self.assertTrue(result["percepts"])


if __name__ == "__main__":
    unittest.main()
