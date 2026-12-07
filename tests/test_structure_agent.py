import unittest
import pandas as pd
from fia.structure_agent import StructureAgent


class StructureAgentTests(unittest.TestCase):
    def make_frame(self, closes):
        idx = pd.date_range("2026-01-01T00:00:00Z", periods=len(closes), freq="h")
        return pd.DataFrame({
            "open": closes, "high": [x + 0.5 for x in closes],
            "low": [x - 0.5 for x in closes], "close": closes,
        }, index=idx)

    def test_analysis_returns_structure_fields(self):
        closes = [10,11,12,11,10,11,12,13,12,11,12,13,14,13,12,
                  13,14,15,14,13,14,15,16,15,14,15,16,17,16,15,
                  16,17,18,17,16,17,18,19,18,17,18,19,20,19,18]
        result = StructureAgent().analyze_frame(self.make_frame(closes), "H1")
        self.assertIn(result["trend"], ("BULLISH", "BEARISH", "NEUTRAL"))
        self.assertIsInstance(result["swing_highs"], list)
        self.assertIsInstance(result["swing_lows"], list)
        self.assertIn("retest_confirmed", result)
        self.assertIn("liquidity_sweep", result)
        self.assertIn("break_type", result)

    def test_insufficient_data_is_rejected(self):
        with self.assertRaises(ValueError):
            StructureAgent().analyze_frame(self.make_frame([1,2,3,4,5,6,7,8,9,10]), "H1")


if __name__ == "__main__":
    unittest.main()
