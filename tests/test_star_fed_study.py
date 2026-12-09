import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import star_fed_study as sf  # noqa: E402


class StarFedTest(unittest.TestCase):
    def test_the_session_after_a_decision(self):
        sessions = [date(2026, 12, 8), date(2026, 12, 9), date(2026, 12, 10), date(2026, 12, 11)]
        self.assertEqual(sf.fed_sessions([date(2026, 12, 9)], sessions), {date(2026, 12, 10)})
        # a Friday decision moves the Monday session
        self.assertEqual(sf.fed_sessions([date(2026, 12, 11)], sessions + [date(2026, 12, 14)]), {date(2026, 12, 14)})

    def test_skip_rules(self):
        fed = {date(2026, 12, 10)}
        self.assertTrue(sf.skip("DAY", date(2026, 12, 10), 20, fed))
        self.assertTrue(sf.skip("MORNING", date(2026, 12, 10), 5, fed))      # the 10:15 lean
        self.assertFalse(sf.skip("MORNING", date(2026, 12, 10), 6, fed))     # 10:25 on
        self.assertFalse(sf.skip("DAY", date(2026, 12, 11), 1, fed))


if __name__ == "__main__":
    unittest.main()
