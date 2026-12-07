import unittest
from fia.backtest import summarize, pip_size


class BacktestSummaryTests(unittest.TestCase):
    def test_pip_sizes(self):
        self.assertEqual(pip_size("USD/JPY"), 0.01)
        self.assertEqual(pip_size("EUR/USD"), 0.0001)

    def test_summary_metrics(self):
        rows = [
            {"exit_time": "2026-01-01T01:00:00+00:00", "net_r": 2.5},
            {"exit_time": "2026-01-02T01:00:00+00:00", "net_r": -1.0},
            {"exit_time": "2026-01-03T01:00:00+00:00", "net_r": 2.0},
        ]
        result = summarize(rows)
        self.assertEqual(result["trades"], 3)
        self.assertAlmostEqual(result["win_rate_pct"], 66.67, places=2)
        self.assertAlmostEqual(result["net_r"], 3.5)
        self.assertAlmostEqual(result["profit_factor"], 4.5)
        self.assertAlmostEqual(result["expectancy_r"], 3.5 / 3, places=4)


if __name__ == "__main__":
    unittest.main()
