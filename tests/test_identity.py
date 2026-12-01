import unittest

from chubbyfish import identity


class IdentityTest(unittest.TestCase):
    def test_explicit_self_and_user_names(self):
        self.assertEqual(identity.extract("记住，你从现在开始叫小鱼")["self_name"], "小鱼")
        self.assertEqual(identity.extract("我叫阿澈")["user_name"], "阿澈")
        self.assertEqual(identity.extract("以后就叫你小肥鱼")["self_name"], "小肥鱼")
        self.assertEqual(identity.extract("叫我阿澈吧")["user_name"], "阿澈")

    def test_questions_do_not_create_identity(self):
        self.assertIsNone(identity.extract("你叫什么名字？")["self_name"])
        self.assertIsNone(identity.extract("我叫什么")["user_name"])
        self.assertIsNone(identity.extract("你叫小鱼吗")["self_name"])


if __name__ == "__main__":
    unittest.main()
