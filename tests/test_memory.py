import tempfile
import unittest
from pathlib import Path

from chubbyfish.memory import PersonalityMemory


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


if __name__ == "__main__":
    unittest.main()
