import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import pandas as pd

from fia.setup_agent import SetupAgent
import fia.main  # Import-time syntax and wiring check for the production scanner


class SetupAgentTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 8, 10, 30, tzinfo=timezone.utc)
        self.index = pd.date_range(end=pd.Timestamp("2026-12-08T09:00:00Z"), periods=80, freq="h")
        self.technical = {"H1": {"adx": 24.0, "rsi": 55.0}}
        self.structure = {"H4": {"trend": "NEUTRAL"}, "H1": {}}

    def run_detect(self, frame, technical=None, structure=None):
        with patch("fia.setup_agent.datetime") as clock:
            clock.now.return_value = self.now
            return SetupAgent.detect({"H1": frame}, technical or self.technical,
                                     structure or self.structure)

    def test_bullish_liquidity_sweep_reclaim(self):
        op = [1.1000] * 80
        high = [1.1010] * 80
        low = [1.0990] * 80
        close = [1.1000] * 80
        op[-1], high[-1], low[-1], close[-1] = 1.0992, 1.1001, 1.0985, 1.0998
        frame = pd.DataFrame({"open": op, "high": high, "low": low, "close": close}, index=self.index)
        structure = {
            "H4": {"trend": "NEUTRAL"},
            "H1": {"liquidity_sweep": "BULLISH", "swing_lows": [1.0990]},
        }
        direction, kind, meta = self.run_detect(frame, structure=structure)
        self.assertEqual((direction, kind), ("LONG", "LIQUIDITY_SWEEP_RECLAIM"))
        self.assertEqual(meta["sweep"], "BELOW_SWING_LOW")

    def test_liquidity_sweep_without_reclaim_is_rejected(self):
        op = [1.1000] * 80
        high = [1.1010] * 80
        low = [1.0990] * 80
        close = [1.1000] * 80
        op[-1], high[-1], low[-1], close[-1] = 1.0992, 1.0995, 1.0985, 1.0988
        frame = pd.DataFrame({"open": op, "high": high, "low": low, "close": close}, index=self.index)
        structure = {
            "H4": {"trend": "NEUTRAL"},
            "H1": {"liquidity_sweep": "BULLISH", "swing_lows": [1.0990]},
        }
        direction, kind, _ = self.run_detect(frame, technical={"H1": {"adx": 10.0, "rsi": 55.0}}, structure=structure)
        self.assertIsNone(direction)
        self.assertIsNone(kind)

    def test_volatility_breakout_after_compression(self):
        close = [1.1000] * 80
        high = [1.1010] * 80
        low = [1.0990] * 80
        op = [1.1000] * 80
        for i in range(50, 79):
            high[i], low[i] = 1.1001, 1.0999
        op[-1], close[-1], high[-1], low[-1] = 1.1000, 1.1020, 1.1022, 1.0999
        frame = pd.DataFrame({"open": op, "high": high, "low": low, "close": close}, index=self.index)
        direction, kind, meta = self.run_detect(frame)
        self.assertEqual((direction, kind), ("LONG", "VOLATILITY_BREAKOUT"))
        self.assertIn("compression", meta)

    def test_session_breakout_from_asian_range(self):
        index = pd.date_range(end=pd.Timestamp("2026-12-08T09:00:00Z"), periods=80, freq="h")
        op = [1.1000] * 80
        high = [1.1010] * 80
        low = [1.0990] * 80
        close = [1.1000] * 80
        for i, stamp in enumerate(index):
            if stamp.date().isoformat() == "2026-12-08" and stamp.hour < 7:
                high[i], low[i] = 1.1010, 1.0990
        op[-1], high[-1], low[-1], close[-1] = 1.1008, 1.1020, 1.1007, 1.1018
        frame = pd.DataFrame({"open": op, "high": high, "low": low, "close": close}, index=index)
        direction, kind, meta = self.run_detect(frame)
        self.assertEqual((direction, kind), ("LONG", "SESSION_BREAKOUT"))
        self.assertEqual(meta["session"], "London/NY UTC")

    def test_range_trade_requires_neutral_h4_and_rejection(self):
        op = [1.1000] * 80
        high = [1.1100] * 80
        low = [1.0900] * 80
        close = [1.1000] * 80
        op[-1], high[-1], low[-1], close[-1] = 1.0910, 1.0920, 1.0895, 1.0918
        frame = pd.DataFrame({"open": op, "high": high, "low": low, "close": close}, index=self.index)
        tech = {"H1": {"adx": 15.0, "rsi": 42.0}}
        direction, kind, _ = self.run_detect(frame, technical=tech)
        self.assertEqual((direction, kind), ("LONG", "RANGE_TRADING"))

    def test_range_trade_blocked_when_h4_is_trending(self):
        op = [1.1000] * 80
        high = [1.1100] * 80
        low = [1.0900] * 80
        close = [1.1000] * 80
        op[-1], high[-1], low[-1], close[-1] = 1.0910, 1.0920, 1.0895, 1.0918
        frame = pd.DataFrame({"open": op, "high": high, "low": low, "close": close}, index=self.index)
        structure = {"H4": {"trend": "BULLISH"}, "H1": {}}
        direction, kind, _ = self.run_detect(frame, technical={"H1": {"adx": 15.0, "rsi": 42.0}},
                                              structure=structure)
        self.assertIsNone(direction)
        self.assertIsNone(kind)

    def test_confluence_is_additive_and_capped(self):
        technical = {"H4": {"ema_slope": "UP"}, "H1": {"ema_slope": "UP", "adx": 25}}
        structure = {"H4": {"trend": "BULLISH"}, "H1": {"break_direction": "BULLISH"}}
        bonus, hits, total = SetupAgent.confluence_bonus("LONG", technical, structure,
                                                         {"direction": "LONG"})
        self.assertEqual((bonus, hits, total), (12, 6, 6))


if __name__ == "__main__":
    unittest.main()
