import unittest

from fia.execution_costs import execution_reference, pip_size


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
        self.assertEqual(result["quote_currency"], "USD")

    def test_unknown_pair_returns_none(self):
        self.assertIsNone(execution_reference("XAU/USD", 2000, 1990, "LONG"))


if __name__ == "__main__":
    unittest.main()
