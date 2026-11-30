import unittest

from chubbyfish.config import contracts_dir, load_config
from chubbyfish.router import ScenarioRouter

CFG = load_config(contracts_dir() / "personalities" / "chubby_calm.json")


class RouterTest(unittest.TestCase):
    def setUp(self):
        self.router = ScenarioRouter(CFG)

    def test_hostility(self):
        route = self.router.route("你根本没用，闭嘴")
        self.assertEqual(route.scenario, "user_hostility")
        self.assertEqual(route.matched, "hostility")
        self.assertGreater(route.confidence, 0.4)

    def test_distress(self):
        route = self.router.route("我最近很难过，感觉撑不住")
        self.assertEqual(route.scenario, "user_distress")
        self.assertGreaterEqual(route.confidence, 0.6)

    def test_task(self):
        route = self.router.route("帮我查一下明天的天气")
        self.assertEqual(route.scenario, "task_request")

    def test_praise(self):
        route = self.router.route("谢谢你，帮了大忙")
        self.assertEqual(route.scenario, "user_praise")

    def test_closing(self):
        route = self.router.route("晚安，明天再聊")
        self.assertEqual(route.scenario, "closing")

    def test_ambiguous(self):
        route = self.router.route("那个你看着办吧")
        self.assertEqual(route.scenario, "ambiguous_request")

    def test_tool_result_overrides_text(self):
        route = self.router.route("（工具返回若干条）", tool_result=True)
        self.assertEqual(route.scenario, "tool_result")
        self.assertEqual(route.matched, "tool_result_override")

    def test_empty_text_falls_back_to_default(self):
        route = self.router.route("")
        self.assertEqual(route.scenario, "casual_chat")
        self.assertEqual(route.matched, "default")

    def test_short_reply_sticks_to_previous_scenario(self):
        route = self.router.route("嗯", prev_scenario="user_hostility")
        self.assertEqual(route.scenario, "user_hostility")
        self.assertEqual(route.matched, "sticky_prev")

    def test_every_matched_scenario_exists(self):
        for text in ["滚", "我好难过", "谢谢", "再见", "随便", "帮我写一段"]:
            route = self.router.route(text)
            self.assertIn(route.scenario, CFG.scenarios)
            self.assertGreaterEqual(route.confidence, 0.0)
            self.assertLessEqual(route.confidence, 1.0)


if __name__ == "__main__":
    unittest.main()
