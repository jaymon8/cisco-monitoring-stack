import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/cisco_sdwan"))
from analytics_model import METRICS, rank_paths, summarize


class AnalyticsTests(unittest.TestCase):
    def test_linear_forecast(self):
        self.assertEqual(summarize({t: 10 + 2*t for t in range(8)}, 7, 1)[0], 26)

    def test_flat_baseline_spike(self):
        self.assertGreater(summarize({**dict.fromkeys(range(7), 1), 7: 30}, 7, 1)[1], 3.5)

    def test_missing_current_hour(self):
        self.assertIsNone(summarize(dict.fromkeys(range(7), 30), 8, 1))

    def test_rank(self):
        limits = dict.fromkeys(METRICS, 10)
        paths = {"mpls": dict.fromkeys(METRICS, 5), "internet": dict.fromkeys(METRICS, 11)}
        self.assertEqual(rank_paths(paths, limits), "mpls")
        del paths["mpls"]["jitter"]
        self.assertIsNone(rank_paths(paths, limits))
