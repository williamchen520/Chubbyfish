import unittest

from chubbyfish.lsm import CATEGORIES, conversation_lsm, counts, lsm


class LsmTest(unittest.TestCase):
    def test_each_category_has_at_least_twenty_words(self):
        self.assertEqual(len(CATEGORIES), 9)
        for name, words in CATEGORIES.items():
            self.assertGreaterEqual(len(words), 20, name)

    def test_identical_style_is_one(self):
        text = "我觉得这个很好，但是我们还要再检查一下。"
        self.assertAlmostEqual(lsm(text, text), 1.0, places=6)

    def test_different_styles_score_lower(self):
        formal = "因此，关于此事，我们按照约定处理，并且已经完成。"
        casual = "我就觉得吧，这事儿吧，你也不用太着急，反正还能再等等。"
        self.assertLess(lsm(formal, casual), lsm(formal, formal))

    def test_longest_match_avoids_double_counting(self):
        raw = counts("我们")
        self.assertEqual(raw["first_person"], 1)

    def test_conversation_aggregation(self):
        score = conversation_lsm(["我觉得可以"], ["我觉得也行"])
        self.assertGreater(score, 0.5)


if __name__ == "__main__":
    unittest.main()
