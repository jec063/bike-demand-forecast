import unittest

from december_holdout import assess_claim


class DecemberClaimTest(unittest.TestCase):
    def test_rejects_exactly_five_percent_and_a_tie_at_any_required_delay(self):
        cases = [(0, 10, 10.5, 12), (1, 10, 11, 12), (2, 10, 9, 12),
                 (3, 10, 9, 12), (6, 10, 9, 12)]
        self.assertFalse(assess_claim(cases)[2])
        cases[0] = (0, 10, 10.49, 12)
        self.assertTrue(assess_claim(cases)[2])
        cases[3] = (3, 10, 10, 12)
        _, wins, passed = assess_claim(cases)
        self.assertEqual(wins, [2, 6])
        self.assertFalse(passed)
