import unittest
from fia.macro_agent import MacroContextAgent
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
