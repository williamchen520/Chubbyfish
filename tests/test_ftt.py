import unittest

from chubbyfish.memory.ftt import apply_view


class FttViewTest(unittest.TestCase):
    def test_expired_verbatim_is_hidden_and_gist_marked(self):
        rows = [
            {"memory_id": "v1", "turn": 1, "kind": None, "text": "原话A",
             "verbatim_until": 2, "source_turns": []},
            {"memory_id": "v2", "turn": 2, "kind": None, "text": "原话B",
             "verbatim_until": 3, "source_turns": []},
            {"memory_id": "g1", "turn": 3, "kind": "consolidated",
             "text": "关于A的要点", "source_turns": [1, 2]},
        ]
        visible = apply_view(rows, current_turn=10)
        ids = [row["memory_id"] for row in visible]
        self.assertNotIn("v1", ids)
        self.assertNotIn("v2", ids)
        self.assertIn("g1", ids)
        self.assertTrue(next(row for row in visible if row["memory_id"] == "g1")["reconstructed"])
        # The source text was not mutated.
        self.assertEqual(rows[0]["text"], "原话A")

    def test_unexpired_verbatim_remains_visible(self):
        rows = [
            {"memory_id": "v1", "turn": 1, "text": "原话",
             "verbatim_until": 10, "source_turns": []},
        ]
        visible = apply_view(rows, current_turn=5)
        self.assertEqual([row["memory_id"] for row in visible], ["v1"])

    def test_missing_gist_hides_expired_source(self):
        rows = [{"memory_id": "v1", "turn": 1, "text": "原话",
                 "verbatim_until": 2, "source_turns": []}]
        self.assertEqual(apply_view(rows, current_turn=10), [])


if __name__ == "__main__":
    unittest.main()
