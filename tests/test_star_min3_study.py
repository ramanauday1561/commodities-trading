import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import star_min3_study as sm  # noqa: E402


class StarMin3Test(unittest.TestCase):
    def test_at_most_two_open(self):
        # leans at k 0, 1, 2 each held 3 leans: the third comes while two are open -> refused
        self.assertEqual(sm.limit_open([(0, 10, 3), (1, 20, 3), (2, 30, 3)]), [10, 20])
        # the first pick frees its slot at k 3: a lean at k 3 is taken
        self.assertEqual(sm.limit_open([(0, 10, 3), (1, 20, 3), (3, 40, 3)]), [10, 20, 40])

    def test_a_stop_frees_the_slot_early(self):
        self.assertEqual(sm.limit_open([(0, -5, 1), (0, 7, 3), (1, 9, 3)]), [-5, 7, 9])


if __name__ == "__main__":
    unittest.main()
