import unittest

from fia.quality_agent import score_signal, score_day_signal


class QualityScoreTests(unittest.TestCase):
    def test_swing_score_is_bounded(self):
        frame = {
            "trend": "BULLISH", "ema_slope": "UP", "adx": 30,
            "rsi": 60, "atr": 1.0,
        }
        levels = {"entry_reference": 100.0, "stop_loss": 99.0,
                  "take_profit": 103.0, "rr_target": 3.0}
        score = score_signal("LONG", {"D1": frame, "H4": frame, "H1": frame}, levels)
        self.assertGreaterEqual(score, 0)
        self.assertLessEqual(score, 100)
        self.assertIsInstance(score, int)

    def test_day_score_is_bounded(self):
        context = {"ema_slope": "UP"}
        m15 = {"adx": 30, "rsi": 60, "atr": 1.0}
        levels = {"entry_reference": 100.0, "stop_loss": 99.0,
                  "take_profit": 103.0, "rr_target": 3.0}
        score = score_day_signal("LONG", context, context, m15, levels)
        self.assertGreaterEqual(score, 0)
        self.assertLessEqual(score, 100)
        self.assertIsInstance(score, int)


if __name__ == "__main__":
    unittest.main()
