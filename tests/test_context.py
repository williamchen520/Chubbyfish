import unittest

from chubbyfish.memory import context as context_module


class ContextTest(unittest.TestCase):
    def test_same_context_is_more_similar(self):
        a = context_module.make_context(23.0, "desktop", "深夜聊项目A")
        b = context_module.make_context(23.5, "desktop", "深夜聊项目A")
        c = context_module.make_context(12.0, "web", "中午聊别的")
        self.assertGreater(context_module.similarity(a, b),
                           context_module.similarity(a, c))
        self.assertGreater(context_module.boost(a, b, 0.2), 0.0)

    def test_missing_context_has_no_boost(self):
        ctx = context_module.make_context(9.0, "desktop", "工作")
        self.assertEqual(context_module.boost(ctx, None), 0.0)
        self.assertEqual(context_module.boost(None, ctx), 0.0)

    def test_hour_wraps_near_midnight(self):
        a = context_module.make_context(23.0, "desktop", "夜")
        b = context_module.make_context(1.0, "desktop", "夜")
        c = context_module.make_context(13.0, "desktop", "夜")
        self.assertGreater(context_module.similarity(a, b),
                           context_module.similarity(a, c))


if __name__ == "__main__":
    unittest.main()
