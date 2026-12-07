import unittest
from fia.macro_agent import MacroContextAgent
from fia.decision_agent import ChiefAnalyst
from fia.correlation_agent import CorrelationAgent
import pandas as pd

class AgentIntegrationTests(unittest.TestCase):
    def test_macro_marks_recent_high_impact_assets(self):
        agent = MacroContextAgent()
        result = agent.analyze({"ready": True, "items": [
            {"impact": "HIGH", "age_hours": 1.0, "assets": ["USD"]}
        ]}, {"ready": True, "provider": "test"})
        self.assertEqual(result["status"], "READY")
        self.assertIn("USD", result["blocked_currencies"])
        self.assertTrue(agent.risk_for_symbol("EUR/USD", result)["blocked"])
        self.assertFalse(agent.risk_for_symbol("EUR/GBP", result)["blocked"])

    def test_correlation_blocks_weaker_same_direction_candidate(self):
        idx = pd.date_range("2026-01-01", periods=100, freq="h", tz="UTC")
        values = [1.0 + i * 0.001 for i in range(100)]
        frames = {
            "EUR/USD": {"frames": {"H1": pd.DataFrame({"close": values}, index=idx)}},
            "GBP/USD": {"frames": {"H1": pd.DataFrame({"close": [v * 1.1 for v in values]}, index=idx)}},
        }
        decisions = [
            {"symbol": "EUR/USD", "direction": "LONG", "status": "FINAL_SIGNAL", "quality_score": 88},
            {"symbol": "GBP/USD", "direction": "LONG", "status": "FINAL_SIGNAL", "quality_score": 80},
        ]
        result = CorrelationAgent().analyze(frames, decisions)
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["filtered"], ["GBP/USD"])
        self.assertEqual(decisions[1]["status"], "CORRELATION_BLOCK")

    def test_correlation_does_not_block_opposite_directions(self):
        idx = pd.date_range("2026-01-01", periods=100, freq="h", tz="UTC")
        values = [1.0 + i * 0.001 for i in range(100)]
        frames = {
            "EUR/USD": {"frames": {"H1": pd.DataFrame({"close": values}, index=idx)}},
            "GBP/USD": {"frames": {"H1": pd.DataFrame({"close": [v * 1.1 for v in values]}, index=idx)}},
        }
        decisions = [
            {"symbol": "EUR/USD", "direction": "LONG", "status": "FINAL_SIGNAL", "quality_score": 88},
            {"symbol": "GBP/USD", "direction": "SHORT", "status": "FINAL_SIGNAL", "quality_score": 80},
        ]
        result = CorrelationAgent().analyze(frames, decisions)
        self.assertEqual(result["filtered"], [])


class PullbackSetupTests(unittest.TestCase):
    def make_inputs(self, direction="LONG", d1="BULLISH"):
        bullish = direction == "LONG"
        technical = {
            "D1": {"trend": d1},
            "H4": {"ema_slope": "UP" if bullish else "DOWN"},
            "H1": {"close": 1.1010 if bullish else 1.0990,
                   "ema_fast": 1.1000, "ema_slow": 1.0980 if bullish else 1.1020,
                   "atr": 0.0020, "rsi": 55 if bullish else 45, "adx": 16},
        }
        structure = {
            "D1": {"trend": d1},
            "H4": {"trend": "BULLISH" if bullish else "BEARISH"},
            "H1": {"last_open": 1.0990 if bullish else 1.1010,
                   "last_high": 1.1020 if bullish else 1.1010,
                   "last_low": 1.0995 if bullish else 1.0980,
                   "last_close": 1.1010 if bullish else 1.0990},
        }
        return technical, structure

    def test_bullish_pullback_is_detected(self):
        technical, structure = self.make_inputs("LONG")
        self.assertEqual(ChiefAnalyst._pullback_direction(technical, structure), "LONG")

    def test_bearish_pullback_is_detected(self):
        technical, structure = self.make_inputs("SHORT", "BEARISH")
        self.assertEqual(ChiefAnalyst._pullback_direction(technical, structure), "SHORT")

    def test_opposing_daily_trend_blocks_pullback(self):
        technical, structure = self.make_inputs("LONG", "BEARISH")
        self.assertIsNone(ChiefAnalyst._pullback_direction(technical, structure))

    def test_weak_adx_blocks_pullback(self):
        technical, structure = self.make_inputs("LONG")
        technical["H1"]["adx"] = 10
        self.assertIsNone(ChiefAnalyst._pullback_direction(technical, structure))
