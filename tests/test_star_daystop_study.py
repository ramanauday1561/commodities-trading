import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import star_daystop_study as sd  # noqa: E402


class StarDayStopTest(unittest.TestCase):
    # (start, free, stopped, rs) with lean indexes
    DAY = [(0, 1, True, -700), (1, 2, True, -650), (5, 8, False, 300), (6, 7, True, -800)]

    def test_today_takes_every_pick_room_allows(self):
        self.assertEqual(sd.run_day(self.DAY, None), [-700, -650, 300, -800])

    def test_stop_after_first_stop_out(self):
        # the first pick is stopped at index 1: the lean at 1 comes when the stop is known -> no more picks
        self.assertEqual(sd.run_day(self.DAY, 1), [-700])

    def test_stop_after_second_stop_out(self):
        self.assertEqual(sd.run_day(self.DAY, 2), [-700, -650])

    def test_a_stop_not_yet_hit_does_not_count(self):
        # first pick stopped only at index 4; the lean at 1 is still bought under STOP1
        self.assertEqual(sd.run_day([(0, 4, True, -1), (1, 4, False, 5), (4, 7, False, 9)], 1), [-1, 5])

    def test_times_work_as_strings(self):
        day = [("12:55", "13:00", True, -750), ("13:05", "13:20", True, -740), ("14:35", "15:05", False, -30)]
        self.assertEqual(sd.run_day(day, 2), [-750, -740])
        self.assertEqual(sd.run_day(day, 1), [-750])


if __name__ == "__main__":
    unittest.main()
