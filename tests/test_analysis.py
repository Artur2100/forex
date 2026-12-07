import unittest
from fia.risk_agent import RiskAgent
from fia.decision_agent import ChiefAnalyst
from fia.journal import add_alert, summary
from fia.config import MIN_REWARD_RISK

def bullish_structure():
    return {
        "D1":{"trend":"BULLISH","swing_lows":[98.5],"swing_highs":[104.5],"fresh":True,"break_direction":None,"break_type":None,"retest_confirmed":False,"liquidity_sweep":None},
        "H4":{"trend":"BULLISH","swing_lows":[98.5],"swing_highs":[104.5],"fresh":True,"break_direction":None,"break_type":None,"retest_confirmed":False,"liquidity_sweep":None},
        "H1":{"trend":"BULLISH","swing_lows":[98.5],"swing_highs":[104.5],"fresh":True,"break_direction":"BULLISH","break_type":"BOS","bars_since_break":1,"retest_confirmed":True,"liquidity_sweep":None},
    }

class RiskTests(unittest.TestCase):
    def test_long_levels_use_structural_rr(self):
        levels=RiskAgent().provisional_levels("LONG",100,1,{"swing_lows":[98.5],"swing_highs":[104.5]})
        self.assertAlmostEqual(levels["stop_loss"],98.35); self.assertAlmostEqual(levels["take_profit"],104.5)
        self.assertGreaterEqual(levels["rr_target"],MIN_REWARD_RISK)
    def test_short_levels_use_structural_rr(self):
        levels=RiskAgent().provisional_levels("SHORT",100,1,{"swing_lows":[95.5],"swing_highs":[101.5]})
        self.assertAlmostEqual(levels["stop_loss"],101.65); self.assertAlmostEqual(levels["take_profit"],95.5)
        self.assertGreaterEqual(levels["rr_target"],MIN_REWARD_RISK)
    def test_structure_below_minimum_rr_is_rejected(self):
        self.assertIsNone(RiskAgent().provisional_levels("LONG",100,1,{"swing_lows":[98.5],"swing_highs":[101.5]}))
    def test_missing_data_never_creates_prealert(self):
        self.assertEqual(ChiefAnalyst().decide("TEST",{},{},{},None,RiskAgent())["status"],"DATA_INSUFFICIENT")
    def test_stale_data_never_creates_prealert(self):
        candle={"valid":True,"fresh":False,"trend":"BEARISH","ema_slope":"DOWN","rsi":40,"adx":20,"close":100,"atr":2}
        self.assertEqual(ChiefAnalyst().decide("TEST",{"D1":candle,"H4":candle,"H1":candle},{},{},None,RiskAgent())["status"],"DATA_STALE")
    def test_weak_adx_is_filtered(self):
        base={"valid":True,"fresh":True,"trend":"BULLISH","ema_slope":"UP","rsi":60,"adx":20,"close":100,"atr":1}
        result=ChiefAnalyst().decide("TEST",{"D1":dict(base),"H4":dict(base),"H1":dict(base,adx=10)},{},{},None,RiskAgent(),structure=bullish_structure())
        self.assertEqual(result["status"],"FILTERED")
    def test_score_is_display_only_not_a_gate(self):
        base={"valid":True,"fresh":True,"trend":"BULLISH","ema_slope":"UP","rsi":60,"adx":25,"close":100,"atr":1}
        result=ChiefAnalyst().decide("TEST",{"D1":dict(base),"H4":dict(base),"H1":dict(base)},
            {"ready":False},{},None,RiskAgent(),{"blocked":False},structure=bullish_structure())
        self.assertEqual(result["status"],"TECHNICAL_PREALERT")
        self.assertIn("quality_score",result)
    def test_macro_opposition_rejects_technical_setup(self):
        base={"valid":True,"fresh":True,"trend":"BULLISH","ema_slope":"UP","rsi":60,"adx":25,"close":100,"atr":1}
        macro={"currency_bias":{"EUR":{"bias":"BEARISH"},"USD":{"bias":"BULLISH"}}}
        result=ChiefAnalyst().decide("EUR/USD",{"D1":dict(base),"H4":dict(base),"H1":dict(base)},
            {"ready":True},macro,None,RiskAgent(),{"blocked":False},structure=bullish_structure())
        self.assertEqual(result["status"],"DIRECTIONAL_CONFLICT")
    def test_macro_alignment_is_included_in_signal(self):
        base={"valid":True,"fresh":True,"trend":"BULLISH","ema_slope":"UP","rsi":60,"adx":25,"close":100,"atr":1}
        macro={"currency_bias":{"EUR":{"bias":"BULLISH"},"USD":{"bias":"BEARISH"}}}
        result=ChiefAnalyst().decide("EUR/USD",{"D1":dict(base),"H4":dict(base),"H1":dict(base)},
            {"ready":False},macro,None,RiskAgent(),{"blocked":False},structure=bullish_structure())
        self.assertEqual(result["status"],"TECHNICAL_PREALERT")
        self.assertEqual(result["macro_bias"]["direction"],"LONG")
    def test_journal_adds_unique_alert(self):
        decision={"symbol":"TEST","direction":"LONG","h1":{"bar_time":"2026-01-01T00:00:00+00:00"},
                  "levels":{"entry_reference":100,"stop_loss":99,"take_profit":103,"rr_target":3}}
        rows=[]; self.assertTrue(add_alert(rows,decision)); self.assertFalse(add_alert(rows,decision))
        self.assertEqual(summary(rows)["total_alerts"],1)
    def test_calendar_block_prevents_signal(self):
        base={"valid":True,"fresh":True,"trend":"BULLISH","ema_slope":"UP","rsi":60,"adx":25,"close":100,"atr":1}
        result=ChiefAnalyst().decide("TEST",{"D1":dict(base),"H4":dict(base),"H1":dict(base)},
            {"ready":True},{},None,RiskAgent(),{"blocked":True,"reason":"High impact event"},structure=bullish_structure())
        self.assertEqual(result["status"],"EVENT_RISK_BLOCK")

if __name__=="__main__": unittest.main()
