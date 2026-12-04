import json
import tempfile
import unittest
from pathlib import Path

from chubbyfish.memory import PersonalityMemory, is_memorable, memory_importance


class MemoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.memory = PersonalityMemory(Path(self.tmp.name) / "memory.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_and_recall(self):
        self.memory.add("s1", 2, "我答应过帮你查资料", "deliberate")
        self.memory.add("s1", 5, "我不喜欢被催", "set_boundary")
        recalled = self.memory.recall("s1", "那个资料查到了吗", k=2)
        self.assertTrue(recalled)
        self.assertIn("资料", recalled[0]["text"])

    def test_session_isolation(self):
        self.memory.add("s1", 1, "答应帮你查资料", "deliberate")
        self.memory.add("s2", 1, "答应帮你查资料", "deliberate")
        self.assertEqual(len(self.memory.recall("s2", "资料")), 1)
        self.assertEqual(self.memory.size("s1"), 1)

    def test_empty_query_returns_nothing(self):
        self.memory.add("s1", 1, "答应帮你查资料", "deliberate")
        self.assertEqual(self.memory.recall("s1", ""), [])

    def test_no_match_returns_empty(self):
        self.memory.add("s1", 1, "答应帮你查资料", "deliberate")
        self.assertEqual(self.memory.recall("s1", "天气怎么样"), [])


    def test_per_session_cap_trims_oldest(self):
        memory = PersonalityMemory(Path(self.tmp.name) / "memory.jsonl", max_per_session=3)
        for i in range(5):
            memory.add("s1", i, f"第{i}条记忆", "probe")
        self.assertEqual(memory.size("s1"), 3)
        recalled = memory.recall("s1", "第4条记忆", k=5)
        self.assertIn("第4条", recalled[0]["text"])
        self.assertNotIn("第0条", [row["text"] for row in recalled])

    def test_cap_keeps_other_sessions(self):
        memory = PersonalityMemory(Path(self.tmp.name) / "memory.jsonl", max_per_session=2)
        memory.add("s1", 0, "第一条", "probe")
        memory.add("s2", 0, "别人的记忆", "probe")
        for i in range(4):
            memory.add("s1", i + 1, f"第{i}条", "probe")
        self.assertEqual(memory.size("s1"), 2)
        self.assertEqual(memory.size("s2"), 1)

    def test_importance_tiers(self):
        self.assertGreater(memory_importance("不要催我"), memory_importance("我答应帮你"))
        self.assertGreater(memory_importance("我答应帮你"), memory_importance("上次吵过"))
        self.assertGreater(memory_importance("上次吵过"), memory_importance("我喜欢咖啡"))
        self.assertEqual(memory_importance("今天天气不错"), 2.0)

    def test_importance_breaks_relevance_tie(self):
        self.memory.add("s1", 1, "记住：我喜欢咖啡", "banter")
        self.memory.add("s1", 2, "记住：不要催我", "set_boundary")
        recalled = self.memory.recall("s1", "记住", k=2, current_turn=2)
        self.assertIn("不要催", recalled[0]["text"])

    def test_recency_breaks_tie(self):
        self.memory.add("s1", 1, "记住：边界A", "set_boundary")
        self.memory.add("s1", 10, "记住：边界B", "set_boundary")
        recalled = self.memory.recall("s1", "记住", k=2, current_turn=10)
        self.assertIn("边界B", recalled[0]["text"])


        self.assertTrue(is_memorable("我答应过帮你查资料"))
        self.assertTrue(is_memorable("我不喜欢被催"))
        self.assertTrue(is_memorable("别催我"))
        self.assertFalse(is_memorable("特别累"))
        self.assertFalse(is_memorable("你会喜欢这个人格模型"))
        self.assertFalse(is_memorable("今天好累啊"))
        self.assertFalse(is_memorable(""))

    def test_retention_prunes_old_rows(self):
        path = Path(self.tmp.name) / "retention.jsonl"
        memory = PersonalityMemory(path)
        memory.add("s1", 2, "新的约定", "probe")
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "session_id": "s1", "turn": 1, "text": "旧约定",
                "behavior": "probe", "ts": "2000-01-01T00:00:00+00:00",
            }) + "\n")
        self.assertEqual(memory.prune(30), 1)
        texts = [row["text"] for row in memory.recall("s1", "约定", k=10)]
        self.assertNotIn("旧约定", texts)
        self.assertIn("新的约定", texts)

    def test_global_cap_drops_oldest_rows(self):
        memory = PersonalityMemory(
            Path(self.tmp.name) / "global.jsonl",
            max_per_session=10,
            max_total_rows=3,
        )
        for i in range(5):
            memory.add(f"s{i % 2}", i, f"第{i}条", "probe")
        self.assertLessEqual(memory.size(), 3)
        self.assertGreaterEqual(memory.size(), 1)

    def test_cache_sees_external_append(self):
        memory = PersonalityMemory(Path(self.tmp.name) / "memory.jsonl")
        memory.add("s1", 1, "答应帮你查资料", "deliberate")
        self.assertEqual(memory.size("s1"), 1)
        other = PersonalityMemory(Path(self.tmp.name) / "memory.jsonl")
        other.add("s1", 2, "资料找到了", "probe")
        self.assertEqual(memory.size("s1"), 2)


    def test_synthetic_prompt_is_not_stored_or_recalled(self):
        prompt = "【你脑子里的记忆】【刚才和主人聊过】主人：你：测试"
        self.assertIsNone(self.memory.add("s1", 1, prompt, "probe"))
        self.assertEqual(self.memory.size("s1"), 0)
        self.assertEqual(self.memory.recall("s1", prompt), [])

    def test_synthetic_idle_prompt_is_not_recalled(self):
        from chubbyfish.memory.store import _encode_row
        from chubbyfish.memory.tokens import is_synthetic_prompt
        prompt = "那个叫的嘞，我也没听出个头尾。请从记忆或桌面上正在做的事里挑一个具体的话题。"
        self.assertTrue(is_synthetic_prompt(prompt))
        row = {
            "session_id": "s1", "turn": 1, "text": prompt, "behavior": "idle",
            "importance": 9.0, "status": "active", "memory_id": "bad",
        }
        self.memory.path.write_text(
            json.dumps(_encode_row(row), ensure_ascii=False) + "\n", encoding="utf-8"
        )
        self.assertEqual(self.memory.recall("s1", "名字 记忆", k=3), [])


    def test_integrity_fields_and_verify(self):
        row = self.memory.add("s1", 1, "记住：边界A", "set_boundary")
        self.assertTrue(row["memory_id"].startswith("ep_"))
        self.assertEqual(len(row["text_hash"]), 64)
        self.assertEqual(len(row["payload_mac"]), 64)
        result = self.memory.verify("s1")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["checked"], 1)
        self.assertEqual(result["legacy"], 0)

    def test_verify_detects_tampered_text(self):
        self.memory.add("s1", 1, "记住：边界A", "set_boundary")
        self.memory._ensure_loaded()
        self.memory._cache["s1"][0]["text"] = "被改过的内容"
        self.memory._flush()
        result = self.memory.verify("s1")
        self.assertFalse(result["ok"])
        self.assertEqual(result["content_changed"], 1)
        self.assertEqual(result["mac_invalid"], 0)

    def test_verify_reports_legacy_rows(self):
        from chubbyfish.memory.store import _encode_row
        row = {"session_id": "s1", "turn": 1, "text": "旧记忆",
               "behavior": "probe", "status": "active", "memory_id": "old-id"}
        self.memory.path.write_text(
            json.dumps(_encode_row(row), ensure_ascii=False) + "\n", encoding="utf-8"
        )
        result = self.memory.verify("s1")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["legacy"], 1)
        self.assertEqual(result["checked"], 0)

    def test_backfill_adds_integrity_to_legacy_rows(self):
        from chubbyfish.memory.store import _encode_row
        row = {"session_id": "s1", "turn": 1, "text": "旧记忆",
               "behavior": "probe", "status": "active"}
        self.memory.path.write_text(
            json.dumps(_encode_row(row), ensure_ascii=False) + "\n", encoding="utf-8"
        )
        result = self.memory.backfill_integrity("s1")
        self.assertEqual(result["filled"], 1)
        self.assertEqual(result["id_filled"], 1)
        verified = self.memory.verify("s1")
        self.assertTrue(verified["ok"], verified)
        self.assertEqual(verified["checked"], 1)
        self.assertTrue(self.memory._cache["s1"][0]["memory_id"].startswith("ep_"))

    def test_audit_chain_records_and_verifies(self):
        self.memory.add("s1", 1, "记住：边界A", "set_boundary")
        result = self.memory.verify_audit()
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["rows"], 1)
        self.assertEqual(result["checked"], 1)
        self.assertTrue(self.memory.audit_path.exists())

    def test_audit_detects_tampered_ledger(self):
        self.memory.add("s1", 1, "记住：边界A", "set_boundary")
        self.assertTrue(self.memory.verify_audit()["ok"])
        lines = self.memory.audit_path.read_text(encoding="utf-8").splitlines()
        row = json.loads(lines[0])
        row["text_hash"] = "0" * 64
        lines[0] = json.dumps(row, ensure_ascii=False)
        self.memory.audit_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        result = self.memory.verify_audit()
        self.assertFalse(result["ok"])
        self.assertGreaterEqual(result["broken"], 1)

    def test_efficacy_recall_and_adoption(self):
        self.memory.add("s1", 1, "记住：边界A", "set_boundary")
        self.memory.recall("s1", "边界", k=1, current_turn=1)
        first = self.memory.efficacy_report()
        self.assertEqual(first["delivered"], 1)
        self.memory.record_usage("s1", 2, "边界", window=4)
        second = self.memory.efficacy_report()
        self.assertEqual(second["adopted"], 1)
        self.assertEqual(second["silent"], 0)
        self.assertGreater(second["adoption_rate"], 0)

    def test_efficacy_silent_signal(self):
        self.memory.add("s1", 1, "记住：边界A", "set_boundary")
        self.memory.recall("s1", "边界", k=1, current_turn=1)
        self.memory.record_usage("s1", 2, "今天天气", window=4)
        report = self.memory.efficacy_report()
        self.assertEqual(report["silent"], 1)
        self.assertEqual(report["adopted"], 0)

    def test_consolidation_gist_and_integrity(self):
        a = self.memory.add("s1", 1, "我答应帮你查资料", "deliberate",
                            affect_tag={"v": -0.4, "a": 0.2})
        b = self.memory.add("s1", 2, "资料已经找到了", "probe",
                            affect_tag={"v": 0.2, "a": 0.1})
        a["access_turns"] = [1, 2]
        b["access_turns"] = [2, 3]
        result = self.memory.consolidate(
            "s1", 3, {"enabled": True, "min_group": 2, "min_access": 2}
        )
        self.assertGreaterEqual(result["created"], 1)
        rows = self.memory._cache["s1"]
        consolidated = next(row for row in rows if row.get("kind") == "consolidated")
        self.assertIn("gist", consolidated)
        self.assertEqual(len(consolidated["source_turns"]), 2)
        self.assertTrue(consolidated["text_hash"])
        self.assertTrue(consolidated["payload_mac"])
        self.assertTrue(self.memory.verify("s1")["ok"])
        self.assertTrue(self.memory.verify_audit()["ok"])

    def test_sleep_applies_shy_offset(self):
        self.memory.add("s1", 1, "记住：边界A", "set_boundary")
        result = self.memory.sleep(decay=0.97)
        self.assertEqual(result["rows"], 1)
        row = self.memory._cache["s1"][0]
        self.assertLess(row["sleep_offset"], 0)
        self.assertTrue(self.memory.verify("s1")["ok"])
        self.assertTrue(self.memory.verify_audit()["ok"])

    def test_ftt_recall_returns_reconstructed_gist(self):
        memory = PersonalityMemory(
            Path(self.tmp.name) / "ftt.jsonl",
            ftt_cfg={"enabled": True, "verbatim_ttl_turns": 2},
        )
        a = memory.add("s1", 1, "我答应帮你查资料", "deliberate")
        b = memory.add("s1", 2, "资料已经找到了", "probe")
        a["access_turns"] = [1, 2]
        b["access_turns"] = [2, 3]
        result = memory.consolidate(
            "s1", 5, {"enabled": True, "min_group": 2, "min_access": 2}
        )
        self.assertGreaterEqual(result["created"], 1)
        recalled = memory.recall("s1", "资料", k=5, current_turn=20)
        self.assertTrue(recalled)
        self.assertTrue(any(row.get("reconstructed") for row in recalled))
        self.assertFalse(any(row.get("memory_id") == a["memory_id"] for row in recalled))

    def test_reconsolidation_requires_labile_second_recall(self):
        row = self.memory.add("s1", 1, "记住：边界A", "set_boundary",
                              affect_tag={"v": -0.8, "a": 0.0})
        target = {"v": 0.5, "a": 0.2}
        first = self.memory.reconsolidate(
            "s1", [{"memory_id": row["memory_id"]}], target,
            current_turn=1, window_turns=3,
        )
        self.assertEqual(first, [])
        self.assertEqual(row["affect_tag"]["v"], -0.8)
        self.assertEqual(row["labile_until"], 4)
        digest = row["text_hash"]
        second = self.memory.reconsolidate(
            "s1", [{"memory_id": row["memory_id"]}], target,
            current_turn=2, window_turns=3,
        )
        self.assertTrue(second)
        self.assertGreater(row["affect_tag"]["v"], -0.8)
        self.assertEqual(row["text_hash"], digest)
        self.assertEqual(row["labile_until"], 5)

    def test_tagging_capture_boosts_weak_memory(self):
        memory = PersonalityMemory(Path(self.tmp.name) / "tag.jsonl")
        memory.configure_tagging({
            "enabled": True, "weak_importance": 6.0,
            "window_turns": 4, "arousal_threshold": 0.6, "boost": 1.0,
        })
        row = memory.add("s1", 1, "顺便说一句", "probe", importance=3.0)
        self.assertEqual(row["tagged_until"], 5)
        before = row["importance"]
        digest = row["text_hash"]
        self.assertEqual(memory.capture("s1", 6, 0.8), [])
        self.assertEqual(memory.capture("s1", 2, 0.2), [])
        captured = memory.capture("s1", 2, 0.8)
        self.assertEqual(len(captured), 1)
        self.assertGreater(row["importance"], before)
        self.assertEqual(row["text_hash"], digest)
        self.assertEqual(memory.capture("s1", 3, 0.9), [])
        self.assertTrue(memory.verify_audit()["ok"])

    def test_strong_memory_is_not_tagged(self):
        memory = PersonalityMemory(Path(self.tmp.name) / "tag-strong.jsonl")
        memory.configure_tagging({"enabled": True, "weak_importance": 6.0})
        row = memory.add("s1", 1, "重要边界", "set_boundary", importance=9.0)
        self.assertNotIn("tagged_until", row)

    def test_promise_opens_zeigarnik_loop(self):
        memory = PersonalityMemory(Path(self.tmp.name) / "loop.jsonl")
        memory.configure_zeigarnik({"enabled": True, "boost": 0.4})
        row = memory.add(
            "s1", 1, "我答应帮你查资料", "deliberate",
            admission={"forced_reason": "promise_contract", "decision": "STORE"},
        )
        self.assertEqual(row["loop_status"], "open")
        self.assertGreater(row["loop_boost"], 0)
        self.assertEqual(len(memory.list_open_loops("s1")), 1)
        memory.close_loop("s1", row["memory_id"], current_turn=3)
        self.assertEqual(memory.list_open_loops("s1"), [])
        self.assertEqual(row["loop_status"], "closed")

    def test_retrieval_induced_forgetting_marks_competitor(self):
        memory = PersonalityMemory(Path(self.tmp.name) / "rif.jsonl")
        memory.configure_rif({
            "enabled": True, "window_turns": 6,
            "similarity": 0.2, "penalty": 0.3,
        })
        a = memory.add("s1", 1, "项目A报告下载", "deliberate", importance=8)
        b = memory.add("s1", 2, "项目A附件下载", "deliberate", importance=8)
        selected = memory.recall("s1", "项目A报告", k=1, current_turn=3)
        self.assertEqual(selected[0]["memory_id"], a["memory_id"])
        self.assertEqual(b["rif_until"], 9)
        self.assertGreater(b["rif_penalty"], 0)
        # After the window it is no longer suppressed.
        self.assertEqual(memory.recall("s1", "项目A附件", k=1, current_turn=10)[0]["memory_id"],
                         b["memory_id"])


if __name__ == "__main__":
    unittest.main()
