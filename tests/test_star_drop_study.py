"""The total-loss limit's study (no network)."""
import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import star_drop_study as s  # noqa: E402


class Drop(unittest.TestCase):
    def test_the_day_that_reaches_the_limit_counts_and_only_later_days_are_skipped(self):
        x = pd.Series([5.0, -6, -4, -9, 7, 3])
        self.assertEqual(list(s.paused(x, 10, 2)), [5, -6, -4, 0, 0, 3])

    def test_a_fresh_start_after_the_pause(self):
        x = pd.Series([-10.0, 99, -9, 1, -2])
        self.assertEqual(list(s.paused(x, 10, 1)), [-10, 0, -9, 1, -2])

    def test_a_limit_never_reached_changes_nothing(self):
        x = pd.Series([5.0, -6, 4])
        self.assertEqual(list(s.paused(x, 100, 9)), list(x))

    def test_fall_counts_from_the_start_too(self):
        self.assertEqual(s.fall(pd.Series([-3.0, 1, -4])), 6)
        self.assertEqual(s.fall(pd.Series([5.0, -2, 4, -6])), 6)

    def test_rule(self):
        self.assertTrue(s.holds((100, 100), (75, 90)))
        self.assertFalse(s.holds((100, 100), (76, 200)))
        self.assertFalse(s.holds((100, 100), (10, 89)))


if __name__ == "__main__":
    unittest.main()
