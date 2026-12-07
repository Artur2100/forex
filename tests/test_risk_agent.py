import unittest

from fia.risk_agent import RiskAgent


class RiskAgentStructureTests(unittest.TestCase):
    def setUp(self):
        self.agent = RiskAgent()

    def test_rejects_trade_when_nearest_obstacle_blocks_minimum_rr(self):
        structure = {
            "D1": {"swing_highs": [101.5, 104.0], "swing_lows": []},
            "H4": {"swing_lows": [99.0], "swing_highs": [101.5, 104.0]},
        }
        # The nearest resistance gives less than 1:2. The farther level must not be cherry-picked.
        result = self.agent.provisional_levels("LONG", 100.0, 1.0, structure, symbol=None)
        self.assertIsNone(result)

    def test_uses_nearest_obstacle_when_rr_is_sufficient(self):
        structure = {
            "D1": {"swing_highs": [105.0], "swing_lows": []},
            "H4": {"swing_lows": [98.0], "swing_highs": [105.0]},
        }
        result = self.agent.provisional_levels("LONG", 100.0, 1.0, structure, symbol=None)
        self.assertIsNotNone(result)
        self.assertEqual(result["take_profit"], 105.0)
        self.assertIn("nearest opposing", result["target_basis"])


if __name__ == "__main__":
    unittest.main()
