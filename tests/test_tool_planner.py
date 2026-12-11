import unittest

from chubbyfish.tool_planner import (
    fallback_calls,
    parse_plan_text,
    plan,
    validate_plan,
)


class ToolPlannerTest(unittest.TestCase):
    def test_valid_model_plan(self):
        calls = validate_plan({
            "calls": [
                {"tool": "github_search", "args": {"query": "HBV", "max_results": 5}},
                {"tool": "zenodo_search", "args": {"query": "HBV"}},
            ],
        })
        self.assertEqual(calls[0]["args"]["max_results"], 5)
        self.assertEqual(calls[1]["tool"], "zenodo_search")

    def test_invalid_tool_falls_back(self):
        result = plan("HBV cccDNA", planner=lambda topic: '{"calls":[{"tool":"shell","args":{}}]}')
        self.assertTrue(result["fallback"])
        self.assertEqual(result["calls"][0]["tool"], "github_search")

    def test_extra_argument_falls_back(self):
        result = plan(
            "HBV",
            planner=lambda topic: '{"calls":[{"tool":"github_search","args":{"query":"HBV","evil":1}}]}',
        )
        self.assertTrue(result["fallback"])
        self.assertIn("unexpected arguments", result["error"])

    def test_markdown_json_is_accepted(self):
        calls = parse_plan_text('```json\n{"calls":[{"tool":"zenodo_search","args":{"query":"x"}}]}\n```')
        self.assertEqual(calls[0]["tool"], "zenodo_search")

    def test_results_are_clamped(self):
        calls = validate_plan({
            "calls": [{"tool": "github_search", "args": {"query": "x", "max_results": 999}}],
        })
        self.assertEqual(calls[0]["args"]["max_results"], 50)

    def test_no_topic_has_no_calls(self):
        self.assertEqual(fallback_calls(""), [])
        self.assertEqual(plan("")["calls"], [])

    def test_no_planner_uses_fallback(self):
        result = plan("single cell", language="python")
        self.assertEqual(result["source"], "fallback")
        self.assertFalse(result["fallback"])
        self.assertEqual(result["calls"][0]["args"]["language"], "python")


if __name__ == "__main__":
    unittest.main()
