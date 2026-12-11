import unittest
from datetime import datetime, timedelta, timezone

from chubbyfish.clinical_context import build


def _row(created_at):
    return {"created_at": created_at.isoformat(timespec="seconds")}


class ClinicalContextTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.formulation = {
            **_row(self.now),
            "presenting": "工作压力大",
            "core_beliefs": ["我必须一直有用"],
            "protective": "愿意求助",
        }
        self.session = {
            **_row(self.now),
            "agenda": ["梳理压力"],
            "status": "open",
        }
        self.alliance = {**_row(self.now), "bond": 0.7, "ruptures": []}
        self.schema = {
            **_row(self.now),
            "schemas": [{
                "trigger": "工作压力",
                "belief": "不帮忙就没价值",
                "coping": "立刻答应",
                "confidence": 0.6,
                "active": True,
            }],
        }

    def test_relevant_schema_is_included(self):
        result = build(
            self.formulation, self.schema, self.session, self.alliance,
            query="今天工作压力很大", now=self.now,
        )
        self.assertTrue(result["injected"])
        self.assertIn("schema", result["sources"])
        self.assertIn("工作压力", result["text"])
        self.assertIn("假设，不是诊断", result["text"])

    def test_irrelevant_schema_is_dropped(self):
        result = build(
            self.formulation, self.schema, self.session, self.alliance,
            query="今晚吃什么", now=self.now,
        )
        self.assertNotIn("schema", result["sources"])
        self.assertNotIn("图式：", result["text"])

    def test_old_session_is_dropped(self):
        old = {**self.session, "created_at": (self.now - timedelta(days=8)).isoformat(timespec="seconds")}
        result = build(self.formulation, self.schema, old, self.alliance, now=self.now)
        self.assertNotIn("session", result["sources"])

    def test_old_formulation_is_dropped(self):
        old = {**self.formulation, "created_at": (self.now - timedelta(days=100)).isoformat(timespec="seconds")}
        result = build(old, self.schema, self.session, self.alliance, now=self.now)
        self.assertNotIn("formulation", result["sources"])

    def test_budget_truncates_safely(self):
        result = build(
            self.formulation, self.schema, self.session, self.alliance,
            query="工作压力", cfg={"max_chars": 150}, now=self.now,
        )
        self.assertLessEqual(len(result["text"]), 160)
        self.assertTrue(result["text"].startswith("【临床摘要】"))

    def test_disabled_returns_empty(self):
        result = build(
            self.formulation, self.schema, self.session, self.alliance,
            cfg={"enabled": False}, now=self.now,
        )
        self.assertEqual(result["text"], "")
        self.assertFalse(result["injected"])


if __name__ == "__main__":
    unittest.main()
