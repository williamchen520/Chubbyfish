import random
import tempfile
import unittest
from pathlib import Path

from chubbyfish.memory.anchors import (
    anchor_hits,
    extract_anchors,
    hash_anchors,
    row_anchor_hashes,
)
from chubbyfish.memory.store import PersonalityMemory
from chubbyfish.memory.views import render_memory_row
from chubbyfish.memory.export import render_candidates_markdown


class MemoryAnchorsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.memory = PersonalityMemory(
            root / "memory.jsonl",
            audit_path=root / "audit.jsonl",
            efficacy_path=root / "efficacy.jsonl",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_extract_and_hash_anchors(self):
        text = "配置在 `C:/Users/x/app.json`，错误 ERR_CODE_1，服务 https://example.test/plugin"
        anchors = extract_anchors(text)
        self.assertIn("c:/users/x/app.json", anchors)
        self.assertIn("err_code_1", anchors)
        self.assertIn("https://example.test/plugin", anchors)
        self.assertIn("8766", extract_anchors("端口 8766 必须保留"))
        self.assertEqual(len(hash_anchors(anchors)), len(set(hash_anchors(anchors))))

    def test_add_stores_anchor_hashes_and_mac_verifies(self):
        row = self.memory.add(
            "s", 1, "配置在 out/plugin_sessions.db，错误 ERR_CODE_1",
            "deliberate", anchors=["plugin_sessions.db"],
        )
        self.assertTrue(row["anchor_hashes"])
        self.assertEqual(self.memory.verify()["ok"], True)
        self.assertGreaterEqual(anchor_hits("out/plugin_sessions.db", row["anchor_hashes"]), 1)
        self.assertEqual(row_anchor_hashes(row), row["anchor_hashes"])

    def test_exact_anchor_recalls_without_lexical_overlap(self):
        self.memory.add(
            "s", 1, "项目入口在 https://example.test/plugin", "deliberate",
        )
        rows = self.memory.recall(
            "s", "https://example.test/plugin", k=1, current_turn=2,
        )
        self.assertEqual(len(rows), 1)
        self.assertGreaterEqual(rows[0]["anchor_hits"], 1)

    def test_safety_guard_is_forced_through_activation(self):
        self.memory.add(
            "s", 1, "自伤风险出现时必须联系人工", "gentle",
            safety_guard=True,
        )
        rows = self.memory.recall_activated(
            "s", "自伤风险", current_turn=2, k=1,
            activation_cfg={"enabled": True},
            rng=random.Random(1),
        )
        self.assertTrue(rows)
        self.assertTrue(rows[0]["safety_guard"])
        self.assertEqual(rows[0]["text"], "自伤风险出现时必须联系人工")

    def test_views_are_progressive(self):
        row = {
            "turn": 2, "behavior": "soothe", "memory_id": "abcdef1234567890",
            "text": "这是一段很长的记忆。" * 30,
            "safety_guard": True,
        }
        l0 = render_memory_row(row, depth="L0")
        l1 = render_memory_row(row, depth="L1", max_chars=40)
        l2 = render_memory_row(row, depth="L2")
        self.assertIn("#abcdef123456", l0)
        self.assertNotIn("这是一段很长的记忆。" * 10, l0)
        self.assertLess(len(l1), len(l2))
        self.assertIn("[安全约束]", l0)
        self.assertIn("这是一段很长的记忆。", l2)
        long_row = {
            "turn": 3, "behavior": "deliberate",
            "text": "这是一段很长的记忆。" * 30 + " 入口 https://example.test/plugin",
        }
        l1_long = render_memory_row(long_row, depth="L1", max_chars=40)
        self.assertIn("https://example.test/plugin", l1_long)

    def test_backfill_legacy_anchor_hashes(self):
        row = self.memory.add("s", 1, "入口 https://example.test/plugin", "deliberate")
        row.pop("anchor_hashes", None)
        result = self.memory.backfill_anchors()
        self.assertEqual(result["changed"], 1)
        self.assertTrue(self.memory._cache["s"][0].get("anchor_hashes"))
        self.assertEqual(self.memory.verify()["ok"], True)

    def test_set_safety_guard_re_signs(self):
        row = self.memory.add("s", 1, "高风险记忆", "deliberate")
        flagged = self.memory.set_safety_guard("s", memory_key=row.get("memory_key"))
        self.assertIsNone(flagged)  # no memory_key was set on this row
        flagged = self.memory.set_safety_guard("s", memory_id=row["memory_id"], guard=True)
        self.assertTrue(flagged["safety_guard"])
        self.assertEqual(self.memory.verify()["ok"], True)
        cleared = self.memory.set_safety_guard("s", memory_id=row["memory_id"], guard=False)
        self.assertFalse(cleared.get("safety_guard"))
        self.assertEqual(self.memory.verify()["ok"], True)


    def test_candidate_inbox_promote_and_dismiss(self):
        row = self.memory.add(
            "s", 1, "候选记忆：用户偏好简短回复", "deliberate",
            status="candidate",
        )
        self.assertEqual(self.memory.recall("s", "偏好简短回复", k=3), [])
        self.assertEqual(len(self.memory.candidates("s")), 1)
        promoted = self.memory.promote_candidate("s", row["memory_id"])
        self.assertEqual(promoted["status"], "active")
        self.assertTrue(self.memory.recall("s", "偏好简短回复", k=3))
        second = self.memory.add(
            "s", 2, "候选记忆：待忽略", "deliberate",
            status="candidate",
        )
        dismissed = self.memory.dismiss_candidate("s", second["memory_id"], "not useful")
        self.assertEqual(dismissed["status"], "dismissed")
        self.assertEqual(self.memory.candidates("s"), [])


    def test_consolidation_candidate_mode_does_not_go_active(self):
        self.memory.add("s", 1, "project alpha needs careful review", "deliberate")
        self.memory.add("s", 2, "project alpha has a second note", "deliberate")
        result = self.memory.consolidate(
            "s", 3, cfg={
                "enabled": True, "candidate_mode": True,
                "min_group": 2, "min_access": 2,
            },
        )
        self.assertGreaterEqual(result["created"], 1)
        candidates = self.memory.candidates("s")
        self.assertTrue(candidates)
        candidate_id = candidates[0]["memory_id"]
        before_ids = {row.get("memory_id") for row in self.memory.recall("s", "project alpha", k=5)}
        self.assertNotIn(candidate_id, before_ids)
        promoted = self.memory.promote_candidate("s", candidate_id)
        self.assertEqual(promoted["status"], "active")
        after_ids = {row.get("memory_id") for row in self.memory.recall("s", "project alpha", k=5)}
        self.assertIn(candidate_id, after_ids)


    def test_candidate_conflict_pre_screen(self):
        self.memory.add("s", 1, "用户喜欢短回复", "deliberate")
        candidate = self.memory.add(
            "s", 2, "用户不喜欢短回复", "deliberate", status="candidate",
        )
        rows = self.memory.candidate_conflicts("s")
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["conflicts"])
        self.assertEqual(rows[0]["conflicts"][0]["kind"], "possible_conflict")
        self.assertIn("短回复", rows[0]["conflicts"][0]["other_text"])
        self.assertEqual(rows[0]["memory_id"], candidate["memory_id"])


    def test_edit_candidate_before_promote(self):
        row = self.memory.add(
            "s", 1, "候选：入口 https://old.example.test/a", "deliberate",
            status="candidate",
        )
        edited = self.memory.update_candidate(
            "s", row["memory_id"], "候选：入口 https://new.example.test/b",
            behavior="gentle",
        )
        self.assertIn("https://new.example.test/b", edited["text"])
        self.assertEqual(edited["behavior"], "gentle")
        self.assertTrue(edited.get("anchor_hashes"))
        self.assertEqual(self.memory.verify()["ok"], True)
        self.assertEqual(self.memory.recall("s", "new.example.test", k=3), [])
        flagged = self.memory.update_candidate(
            "s", row["memory_id"], "候选：入口 https://new.example.test/b",
            safety_guard=True,
        )
        self.assertTrue(flagged["safety_guard"])
        self.assertEqual(self.memory.verify()["ok"], True)
        self.memory.promote_candidate("s", row["memory_id"])
        self.assertTrue(self.memory.recall("s", "new.example.test", k=3))


    def test_candidate_peer_conflicts(self):
        first = self.memory.add(
            "s", 1, "候选：用户喜欢短回复", "deliberate", status="candidate",
        )
        second = self.memory.add(
            "s", 2, "候选：用户不喜欢短回复", "deliberate", status="candidate",
        )
        rows = self.memory.candidate_conflicts("s")
        self.assertEqual(len(rows), 2)
        first_row = next(row for row in rows if row["memory_id"] == first["memory_id"])
        self.assertTrue(first_row["peer_conflicts"])
        self.assertEqual(first_row["peer_conflicts"][0]["memory_id"], second["memory_id"])
        self.assertEqual(first_row["peer_conflicts"][0]["kind"], "possible_conflict")


    def test_markdown_candidate_export(self):
        rows = [{
            "memory_id": "ep_1", "turn": 2, "behavior": "deliberate",
            "importance": 6.0, "text": "候选正文",
            "conflicts": [{
                "kind": "possible_conflict", "memory_id": "ep_0",
                "overlap": 0.5, "other_text": "原记忆",
            }],
            "peer_conflicts": [],
        }]
        text = render_candidates_markdown(rows, "mao")
        self.assertIn("# Chubbyfish Candidate Memories", text)
        self.assertIn("候选正文", text)
        self.assertIn("possible_conflict", text)
        self.assertIn("原记忆", text)


    def test_fts_search_is_active_only_and_anchor_capable(self):
        active = self.memory.add(
            "s", 1, "项目入口 https://example.test/search", "deliberate",
        )
        self.memory.add("s", 2, "项目候选", "deliberate", status="candidate")
        rows = self.memory.search("s", "https://example.test/search", k=5)
        self.assertEqual([row["memory_id"] for row in rows], [active["memory_id"]])
        rows = self.memory.search("s", "项目入口", k=5)
        self.assertEqual([row["memory_id"] for row in rows], [active["memory_id"]])


    def test_fts_prefilter_in_activation(self):
        self.memory.add("s", 1, "项目入口 https://example.test/prefilter", "deliberate")
        self.memory.add("s", 2, "完全无关的内容项目", "deliberate")
        rows = self.memory.recall_activated(
            "s", "https://example.test/prefilter", current_turn=3, k=1,
            activation_cfg={"enabled": True, "fts": {"prefilter": True}},
            embedding_cfg={}, rng=random.Random(1),
        )
        self.assertEqual(len(rows), 1)
        self.assertIn("prefilter", rows[0]["text"])



if __name__ == "__main__":
    unittest.main()
