import tempfile
import unittest
from pathlib import Path

from chubbyfish import emotion
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.prompting import render_chat_anchor
from chubbyfish.types import EmotionEvent, StepInput
from service.core import ChubbyService


class EmotionEpisodeTest(unittest.TestCase):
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

    def test_merge_keeps_distinct_emotions_and_merges_repeats(self):
        prior = [
            {"name": "anger", "label": "生气", "object": "user", "cause": "hostility",
             "felt_intensity": 0.5, "expressed_intensity": 0.3, "action_tendency": "set_boundary"},
            {"name": "sadness", "label": "难过", "object": "user", "cause": "hostility",
             "felt_intensity": 0.3, "expressed_intensity": 0.2, "action_tendency": "seek_support"},
        ]
        incoming = [
            {"name": "anger", "label": "生气", "object": "user", "cause": "hostility",
             "felt_intensity": 0.4, "expressed_intensity": 0.2, "action_tendency": "set_boundary"},
        ]
        merged = emotion.merge(prior, incoming, dt=0.0, half_life_turns=6)
        self.assertEqual(len(merged), 2)
        anger = [row for row in merged if row["name"] == "anger"][0]
        self.assertGreater(anger["felt_intensity"], 0.5)
        self.assertEqual(emotion.persistent_summary(merged).count("生气"), 1)

    def test_episodes_persist_across_decisions(self):
        first = self.service.decide({
            "personality": "mao", "text": "你根本没用",
            "events": [{"type": "user_hostility", "intensity": 1.0}],
        })
        self.assertTrue(first["emotion_episodes"])
        stored = self.service.store.get(first["session_id"])
        self.assertTrue(stored["state"].get("emotion_episodes"))
        second = self.service.decide({
            "session_id": first["session_id"], "personality": "mao", "text": "算了",
        })
        self.assertTrue(second["emotion_episodes"])
        self.assertIn("【持续情绪】", second["chat_directive"])

    def test_persistent_episode_biases_affect(self):
        episodes = [{
            "name": "anger", "label": "生气", "object": "user", "cause": "hostility",
            "felt_intensity": 0.5, "expressed_intensity": 0.4,
            "action_tendency": "set_boundary", "regulation": "none",
        }]
        bias = emotion.affect_bias(episodes, {"episode_carryover_gain": 0.15})
        self.assertLess(bias["dv"], 0)
        self.assertGreater(bias["da"], 0)
        engine = PersonalityEngine(load_config(contracts_dir() / "personalities" / "mao.json"),
                                   seed=15, audit=False)
        try:
            out = engine.step(StepInput(
                "casual_chat", turn=0, emotion_episodes=episodes, elapsed_seconds=0.0,
            ))
        finally:
            engine.close()
        self.assertIn("episode", {row["source"] for row in out.affect_drivers})

    def test_episodes_survive_a_new_session(self):
        first = self.service.decide({
            "personality": "mao", "user_id": "longterm-user",
            "text": "你根本没用",
            "events": [{"type": "user_hostility", "intensity": 1.0}],
        })
        stored = self.service.emotion_objects_get({
            "personality": "mao", "user_id": "longterm-user",
        })
        self.assertTrue(stored["emotions"])
        second = self.service.decide({
            "personality": "mao", "user_id": "longterm-user",
            "text": "今天怎么样",
        })
        self.assertTrue(second["emotion_episodes"])
        self.assertNotEqual(first["session_id"], second["session_id"])

    def test_longterm_decay_drops_old_episode(self):
        import time
        from datetime import datetime, timezone
        old = datetime.fromtimestamp(time.time() - 10 * 86400, timezone.utc).isoformat()
        rows = [{
            "name": "anger", "object": "user", "cause": "hostility",
            "felt_intensity": 0.9, "expressed_intensity": 0.6,
            "last_seen_at": old,
        }]
        decayed = emotion.decay_episodes(rows, half_life_hours=48)
        self.assertTrue(not decayed or decayed[0]["felt_intensity"] < 0.05)

    def test_recalling_knot_relieves_episode(self):
        episodes = [{
            "name": "anger", "object": "user", "cause": "hostility",
            "felt_intensity": 0.5, "expressed_intensity": 0.3,
            "memory_id": "mem-1",
        }]
        recalled = [{"memory_id": "mem-1", "kind": "emotion_knot"}]
        result = emotion.relieve(episodes, recalled, {"enabled": True, "rate": 0.1})
        self.assertLess(result["episodes"][0]["felt_intensity"], 0.5)
        self.assertEqual(len(result["relieved"]), 1)
        untouched = emotion.relieve(episodes, [{"memory_id": "other", "kind": "emotion_knot"}])
        self.assertEqual(untouched["episodes"][0]["felt_intensity"], 0.5)

    def test_unresolved_knot_caps_relationship_states(self):
        result = emotion.relationship_tie(
            [{"name": "anger", "felt_intensity": 0.5, "object": "user"}],
            {"trust": 0.9, "safety": 0.9, "rapport": 0.9, "patience": 0.9},
            {"enabled": True, "rate": 0.5},
        )
        self.assertLess(result["trust"], 0.9)
        self.assertLess(result["safety"], 0.9)
        self.assertLess(result["rapport"], 0.9)

    def test_relationship_tie_is_applied_to_session(self):
        first = self.service.decide({
            "personality": "mao", "user_id": "tie-user",
            "text": "你根本没用",
            "events": [{"type": "user_hostility", "intensity": 1.0}],
        })
        tick = self.service.affect_tick({
            "session_id": first["session_id"], "personality": "mao",
        })
        self.assertLessEqual(tick["relationship"]["trust"], 0.90)
        self.assertLessEqual(tick["relationship"]["safety"], 0.90)

    def test_emotion_arc_end_to_end(self):
        first = self.service.decide({
            "personality": "mao", "user_id": "arc-user",
            "text": "你根本没用",
            "context_summary": "你说我根本没用",
            "events": [{"type": "user_hostility", "intensity": 1.0}],
        })
        anger = [row for row in first["emotion_episodes"] if row["name"] == "anger"][0]
        self.assertTrue(anger["memory_id"])
        stance = self.service.user_get({
            "personality": "mao", "user_id": "arc-user",
        })["user_model"]["emotional_stance"]
        self.assertTrue(stance["unresolved"])

        recalled = self.service.decide({
            "session_id": first["session_id"], "personality": "mao",
            "user_id": "arc-user",
            "text": "你说我根本没用",
            "context_summary": "你说我根本没用",
        })
        self.assertTrue(recalled["emotion_relief"])

        repaired = self.service.decide({
            "session_id": first["session_id"], "personality": "mao",
            "user_id": "arc-user", "text": "对不起，我错了",
        })
        self.assertTrue(repaired["repair"]["closed"])
        repaired_stance = self.service.user_get({
            "personality": "mao", "user_id": "arc-user",
        })["user_model"]["emotional_stance"]
        self.assertFalse(repaired_stance["unresolved"])

    def test_repair_closes_unresolved_knot(self):
        first = self.service.decide({
            "personality": "mao", "user_id": "repair-user",
            "text": "你根本没用",
            "events": [{"type": "user_hostility", "intensity": 1.0}],
        })
        self.assertTrue(first["emotion_episodes"])
        before = self.service.user_get({
            "personality": "mao", "user_id": "repair-user",
        })["user_model"]["emotional_stance"]
        self.assertTrue(before["unresolved"])
        second = self.service.decide({
            "session_id": first["session_id"], "personality": "mao",
            "user_id": "repair-user", "text": "对不起，我错了",
        })
        self.assertTrue(second["repair"]["repaired"])
        after = self.service.user_get({
            "personality": "mao", "user_id": "repair-user",
        })["user_model"]["emotional_stance"]
        self.assertFalse(after["unresolved"])

    def test_rumination_reactivates_strong_negative_episode(self):
        episodes = [{
            "name": "anger", "label": "生气", "object": "user", "cause": "hostility",
            "felt_intensity": 0.5, "expressed_intensity": 0.3,
        }]
        active = emotion.rumination(episodes, {"enabled": True, "threshold": 0.2})
        self.assertTrue(active["active"])
        self.assertLess(active["dv"], 0)
        quiet = emotion.rumination([{
            "name": "anger", "object": "user", "cause": "hostility",
            "felt_intensity": 0.1, "expressed_intensity": 0.1,
        }], {"enabled": True, "threshold": 0.2})
        self.assertFalse(quiet["active"])

    def test_episode_prompt_from_engine(self):
        cfg = load_config(contracts_dir() / "personalities" / "mao.json")
        episodes = [{
            "name": "anger", "label": "生气", "object": "user", "cause": "hostility",
            "felt_intensity": 0.5, "expressed_intensity": 0.3,
            "action_tendency": "set_boundary", "regulation": "none",
        }]
        engine = PersonalityEngine(cfg, seed=14, audit=False)
        try:
            out = engine.step(StepInput(
                "casual_chat", turn=0, emotion_episodes=episodes, elapsed_seconds=0.0,
            ))
        finally:
            engine.close()
        self.assertIn("【持续情绪】", render_chat_anchor(out, cfg))


if __name__ == "__main__":
    unittest.main()
