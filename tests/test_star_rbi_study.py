import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import star_rbi_study as sr  # noqa: E402


class StarRbiTest(unittest.TestCase):
    def test_dates(self):
        self.assertEqual(len(sr.RBI), len(set(sr.RBI)))
        self.assertEqual(sr.RBI, sorted(sr.RBI))
        self.assertIn(date(2026, 12, 4), sr.RBI)
        self.assertIn(date(2020, 3, 27), sr.RBI)                  # off-cycle meeting
        self.assertEqual(sum(d.year == 2024 for d in sr.RBI), 6)

    def test_skip_rules(self):
        rbi = {date(2026, 12, 4)}
        d = date(2026, 12, 4)
        self.assertTrue(sr.skip("DAY", d, 30, rbi))
        self.assertTrue(sr.skip("ANNOUNCE", d, 3, rbi))           # 09:55
        self.assertTrue(sr.skip("ANNOUNCE", d, 8, rbi))           # 10:45
        self.assertFalse(sr.skip("ANNOUNCE", d, 2, rbi))          # 09:45
        self.assertFalse(sr.skip("ANNOUNCE", d, 9, rbi))          # 10:55
        self.assertTrue(sr.skip("MORNING", d, 0, rbi))
        self.assertFalse(sr.skip("DAY", date(2026, 12, 3), 5, rbi))


if __name__ == "__main__":
    unittest.main()
