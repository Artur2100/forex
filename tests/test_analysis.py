import unittest
from fia.risk_agent import RiskAgent
from fia.decision_agent import ChiefAnalyst
from fia.journal import add_alert, summary


def bullish_structure():
    return {
        "D1":{"trend":"BULLISH","swing_lows":[98.5],"swing_highs":[104.5],"fresh":True,
              "break_direction":None,"break_type":None,"retest_confirmed":False,"liquidity_sweep":None},
        "H4":{"trend":"BULLISH","swing_lows":[98.5],"swing_highs":[104.5],"fresh":True,
              "break_direction":None,"break_type":None,"retest_confirmed":False,"liquidity_sweep":None},
        "H1":{"trend":"BULLISH","swing_lows":[98.5],"swing_highs":[104.5],"fresh":True,
              "break_direction":"BULLISH","break_type":"BOS","bars_since_break":1,
              "retest_confirmed":True,"liquidity_sweep":None},
    }


class RiskTests(unittest.TestCase):
    def test_long_levels_have_structural_reward_risk(self):
        levels=RiskAgent().provisional_levels("LONG",100.0,1.0,{"swing_lows":[98.5],"swing_highs":[104.5]})
        self.assertAlmostEqual(levels["stop_loss"],98.35)
        self.assertAlmostEqual(levels["take_profit"],104.5)
        self.assertGreaterEqual(levels["rr_target"],2.5)

    def test_short_levels_have_structural_reward_risk(self):
        levels=RiskAgent().provisional_levels("SHORT",100.0,1.0,{"swing_lows":[95.5],"swing_highs":[101.5]})
        self.assertAlmostEqual(levels["stop_loss"],101.65)
        self.assertAlmostEqual(levels["take_profit"],95.5)
        self.assertGreaterEqual(levels["rr_target"],2.5)

    def test_structure_without_2_5_rr_is_rejected(self):
        levels=RiskAgent().provisional_levels("LONG",100.0,1.0,{"swing_lows":[98.5],"swing_highs":[103.0]})
        self.assertIsNone(levels)

    def test_missing_data_never_creates_prealert(self):
        result=ChiefAnalyst().decide("TEST",{},{},{},None,RiskAgent())
        self.assertEqual(result["status"],"DATA_INSUFFICIENT")

    def test_stale_data_never_creates_prealert(self):
        candle={"valid":True,"fresh":False,"trend":"BEARISH","ema_slope":"DOWN",
                "rsi":40.0,"adx":20.0,"close":100.0,"atr":2.0}
        result=ChiefAnalyst().decide("TEST",{"D1":candle,"H4":candle,"H1":candle},{},{},None,RiskAgent())
        self.assertEqual(result["status"],"DATA_STALE")

    def test_weak_adx_never_creates_prealert(self):
        base={"valid":True,"fresh":True,"trend":"BULLISH","ema_slope":"UP","rsi":60.0,"adx":20.0,
              "close":100.0,"atr":1.0}
        result=ChiefAnalyst().decide("TEST",{"D1":dict(base),"H4":dict(base),"H1":dict(base,adx=10.0)},
            {},{},None,RiskAgent(),structure=bullish_structure())
        self.assertEqual(result["status"],"FILTERED")

    def test_journal_adds_unique_hypothetical_alert(self):
        decision={"symbol":"TEST","direction":"LONG","h1":{"bar_time":"2026-01-01T00:00:00+00:00"},
                  "levels":{"entry_reference":100,"stop_loss":99,"take_profit":103,"rr_target":3.0}}
        rows=[]
        self.assertTrue(add_alert(rows,decision))
        self.assertFalse(add_alert(rows,decision))
        self.assertEqual(summary(rows)["total_alerts"],1)
        self.assertEqual(rows[0]["rr_target"],"3.00")

    def test_confirmed_trend_setup_emits_prealert_if_news_gate_closed(self):
        base={"valid":True,"fresh":True,"trend":"BULLISH","ema_slope":"UP","rsi":60.0,"adx":25.0,
              "close":100.0,"atr":1.0}
        result=ChiefAnalyst().decide("TEST",{"D1":dict(base),"H4":dict(base),"H1":dict(base)},
            {"ready":False},{},None,RiskAgent(),{"blocked":False},structure=bullish_structure())
        self.assertEqual(result["status"],"TECHNICAL_PREALERT")
        self.assertEqual(result["setup_type"],"TREND_FOLLOWING")
        self.assertGreaterEqual(result["quality_score"],75)

    def test_confirmed_reversal_requires_h4_choch_h1_retest_and_sweep(self):
        technical={
            "D1":{"valid":True,"fresh":True,"trend":"BEARISH","ema_slope":"DOWN","rsi":40.0,"adx":25.0,"close":100.0,"atr":1.0},
            "H4":{"valid":True,"fresh":True,"trend":"BULLISH","ema_slope":"UP","rsi":60.0,"adx":25.0,"close":100.0,"atr":1.0},
            "H1":{"valid":True,"fresh":True,"trend":"BULLISH","ema_slope":"UP","rsi":60.0,"adx":25.0,"close":100.0,"atr":1.0},
        }
        structure={
            "D1":{"trend":"BEARISH","swing_lows":[95.0],"swing_highs":[110.0],"fresh":True,
                  "break_direction":None,"break_type":None,"retest_confirmed":False,"liquidity_sweep":None},
            "H4":{"trend":"BEARISH","swing_lows":[97.0],"swing_highs":[104.5],"fresh":True,
                  "break_direction":"BULLISH","break_type":"CHOCH","bars_since_break":2,
                  "retest_confirmed":False,"liquidity_sweep":"BULLISH"},
            "H1":{"trend":"BULLISH","swing_lows":[98.5],"swing_highs":[104.5],"fresh":True,
                  "break_direction":"BULLISH","break_type":"BOS","bars_since_break":1,
                  "retest_confirmed":True,"liquidity_sweep":None},
        }
        result=ChiefAnalyst().decide("TEST",technical,{"ready":False},{},None,RiskAgent(),
            {"blocked":False},structure=structure)
        self.assertEqual(result["status"],"TECHNICAL_PREALERT")
        self.assertEqual(result["setup_type"],"CONFIRMED_REVERSAL")

    def test_calendar_block_prevents_signal(self):
        base={"valid":True,"fresh":True,"trend":"BULLISH","ema_slope":"UP","rsi":60.0,"adx":25.0,
              "close":100.0,"atr":1.0}
        result=ChiefAnalyst().decide("TEST",{"D1":dict(base),"H4":dict(base),"H1":dict(base)},
            {"ready":True},{},None,RiskAgent(),{"blocked":True,"reason":"High impact event"},
            structure=bullish_structure())
        self.assertEqual(result["status"],"EVENT_RISK_BLOCK")


    def test_recent_macro_news_blocks_relevant_pair(self):
        from fia.macro_agent import MacroContextAgent
        base={"valid":True,"fresh":True,"trend":"BULLISH","ema_slope":"UP","rsi":60.0,"adx":25.0,
              "close":100.0,"atr":1.0}
        news={"ready":True,"items":[{"impact":"HIGH","age_hours":1.0,"assets":["USD"]}]}
        macro=MacroContextAgent().analyze(news,{"ready":True,"provider":"test"})
        result=ChiefAnalyst().decide("EUR/USD",
            {"D1":dict(base),"H4":dict(base),"H1":dict(base)},
            news,macro,None,RiskAgent(),{"blocked":False},structure=bullish_structure())
        self.assertEqual(result["status"],"MACRO_NEWS_BLOCK")


if __name__ == "__main__":
    unittest.main()
