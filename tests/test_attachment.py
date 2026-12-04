import unittest

from chubbyfish.attachment import AttachmentState, classify, observe, update


class AttachmentTest(unittest.TestCase):
    def test_insensitivity_drives_avoidance_only(self):
        state = observe("insensitive", dt=10.0)
        self.assertGreater(state.avoidance, 0.8)
        self.assertAlmostEqual(state.ambivalence, 0.0, places=6)

    def test_unresponsiveness_drives_ambivalence_only(self):
        state = observe("unresponsive", dt=10.0)
        self.assertGreater(state.ambivalence, 0.8)
        self.assertAlmostEqual(state.avoidance, 0.0, places=6)

    def test_responsive_care_reduces_both(self):
        state = AttachmentState(0.9, 0.9)
        for _ in range(20):
            state = observe("sensitive", dt=1.0, state=state)
        self.assertLess(state.avoidance, 0.1)
        self.assertLess(state.ambivalence, 0.1)

    def test_dimensions_are_bounded_and_classified(self):
        state = update(AttachmentState(), 2.0, -1.0, dt=10.0)
        self.assertGreaterEqual(state.avoidance, 0.0)
        self.assertLessEqual(state.avoidance, 1.0)
        self.assertEqual(classify(AttachmentState(1.0, 1.0)), "disorganized")
        self.assertEqual(classify(AttachmentState(0.0, 0.0)), "secure")


if __name__ == "__main__":
    unittest.main()
