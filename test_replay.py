import itertools
import unittest
from unittest.mock import patch

import numpy as np

from align import clock, locate, timeline
from engine import events, rank, tokens
from evaluate import metrics


class Retrieval(unittest.TestCase):
    def setUp(self):
        self.rows = events(
            "seconds,period,description\n1,1,Lee dunk\n12,2,Kim corner three\n18,2,Lee dunk",
            20,
        )

    def find(self, q, mode="events", p=""):
        return rank(np.arange(0, 20, 2), np.eye(10), self.rows, q, mode, p, 20)

    def test_bounds(self):
        rows = self.find("dunk")
        self.assertEqual((rows[0]["start"], rows[-1]["end"]), (0, 20))

    def test_period(self):
        self.assertEqual([x["at"] for x in self.find("Lee", p="2")], [18])

    def test_no_match(self):
        self.assertFalse(self.find("miss"))

    def test_aliases(self):
        self.assertEqual(tokens("a three-pointer"), tokens("3PT"))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            events("seconds,description\n20,shot", 20)

    @patch("engine.query_vector", return_value=np.eye(10)[5])
    def test_fusion(self, _):
        self.assertEqual(self.find("corner", "visual")[0]["at"], 10)
        self.assertEqual(self.find("corner", "hybrid")[0]["at"], 12)

    def test_spacing(self):
        times = [r["at"] for r in self.find("")]
        self.assertTrue(all(y - x >= 5 for x, y in itertools.pairwise(times)))

    def test_misses(self):
        self.assertEqual(metrics([1, 2, 0, 0]), [0.25, 0.5, 0.375])


class Clock(unittest.TestCase):
    def test_stop(self):
        points = [(0, 60), (10, 50), (30, 50), (40, 40)]
        self.assertEqual(locate(points, 50), 10)
        self.assertEqual(locate(points, 45), 35)

    def test_gap(self):
        self.assertIsNone(locate([(0, 60), (100, 20)], 40))
        self.assertIsNone(locate([(0, 60)], 70))

    def test_reversal(self):
        with self.assertRaises(ValueError):
            timeline(
                [
                    {"period": 1, "clock": "1:00", "seconds": 0},
                    {"period": 1, "clock": "1:01", "seconds": 2},
                ]
            )

    def test_clock(self):
        self.assertEqual(clock("1:03.2"), 63.2)
        with self.assertRaises(ValueError):
            clock("0:60")
