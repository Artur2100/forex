import unittest
from unittest.mock import patch

from fia.execution_costs import (
    calculate_rub_risk, execution_reference, net_reward_risk, pip_size,
)


class ExecutionCostTests(unittest.TestCase):
    def test_jpy_pip_size(self):
        self.assertEqual(pip_size("AUD/JPY"), 0.01)

    def test_non_jpy_pip_size(self):
        self.assertEqual(pip_size("AUD/USD"), 0.0001)

    def test_audusd_reference_calculation(self):
        result = execution_reference("AUD/USD", 0.6600, 0.6580, "SHORT")
        self.assertAlmostEqual(result["spread_reference_pips"], 2.3)
        self.assertAlmostEqual(result["spread_to_sl_pct"], 11.5)
        self.assertEqual(result["stop_trigger_side"], "Ask")
        self.assertEqual(result["entry_side"], "Bid")
        self.assertEqual(result["quote_currency"], "USD")

    def test_rub_risk_sizing_rounds_down(self):
        result = calculate_rub_risk("EUR/USD", 1.10, 1.09, "LONG",
                                    28000, 1.0, conversion_rate=90.0)
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["risk_budget_rub"], 280.0)
        self.assertLessEqual(result["estimated_risk_rub"], 280.0)
        self.assertEqual(result["recommended_lots"] * 100,
                         round(result["recommended_lots"] * 100))

    def test_missing_conversion_never_fabricates_lot(self):
        result = calculate_rub_risk("EUR/GBP", 0.85, 0.84, "LONG",
                                    28000, conversion_rate=None)
        with patch("fia.execution_costs.quote_to_rub_rate", return_value=None):
            result = calculate_rub_risk("EUR/GBP", 0.85, 0.84, "LONG", 28000)
        self.assertEqual(result["status"], "CONVERSION_UNAVAILABLE")
        self.assertIsNone(result.get("recommended_lots"))

    def test_net_rr_accounts_for_costs(self):
        gross = abs(1.10 - 1.07) / abs(1.10 - 1.09)
        net = net_reward_risk(1.10, 1.09, 1.07, "EUR/USD")
        self.assertLess(net, gross)

    def test_unknown_pair_returns_none(self):
        self.assertIsNone(execution_reference("XAU/USD", 2000, 1990, "LONG"))


if __name__ == "__main__":
    unittest.main()
