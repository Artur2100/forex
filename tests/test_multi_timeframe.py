import unittest
import pandas as pd
from fia.market_agent import MarketAgent
from fia.decision_agent import ChiefAnalyst
from fia.risk_agent import RiskAgent


class H4AggregationTests(unittest.TestCase):
    def test_h4_aggregates_only_fully_closed_hourly_bars(self):
        now=pd.Timestamp("2026-11-27T12:30:00Z")
        idx=pd.date_range("2026-11-27T04:00:00Z",periods=9,freq="h")
        hourly=pd.DataFrame({"open":range(100,109),"high":range(101,110),"low":range(99,108),
                             "close":range(100,109),"volume":[10]*9},index=idx)
        hourly.attrs["source_symbol"]="TEST"
        h4=MarketAgent.build_h4(hourly,now=now)
        self.assertEqual(list(h4.index),[pd.Timestamp("2026-11-27T04:00:00Z"),pd.Timestamp("2026-11-27T08:00:00Z")])
        self.assertEqual(h4.iloc[0]["open"],100)
        self.assertEqual(h4.iloc[0]["high"],104)
        self.assertEqual(h4.iloc[0]["low"],99)
        self.assertEqual(h4.iloc[0]["close"],103)
        self.assertEqual(h4.iloc[0]["volume"],40)
        self.assertEqual(h4.iloc[1]["open"],104)
        self.assertEqual(h4.iloc[1]["high"],108)
        self.assertEqual(h4.iloc[1]["low"],103)
        self.assertEqual(h4.iloc[1]["close"],107)
        self.assertEqual(h4.iloc[1]["volume"],40)

    def test_incomplete_h4_interval_is_excluded(self):
        now=pd.Timestamp("2026-11-27T12:30:00Z")
        idx=pd.date_range("2026-11-27T08:00:00Z",periods=3,freq="h")
        hourly=pd.DataFrame({"open":[1,2,3],"high":[2,3,4],"low":[0,1,2],"close":[1,2,3]},index=idx)
        self.assertTrue(MarketAgent.build_h4(hourly,now=now).empty)


class DecisionTimeframeTests(unittest.TestCase):
    def setUp(self):
        self.frame={"trend":"BULLISH","ema_slope":"UP","valid":True,"fresh":True,
                    "rsi":60,"adx":25,"close":100.0,"atr":1.0}
        self.structure={
            "D1":{"trend":"BULLISH","swing_lows":[98.5],"swing_highs":[104.5],"fresh":True,
                  "break_direction":None,"break_type":None,"retest_confirmed":False,"liquidity_sweep":None},
            "H4":{"trend":"BULLISH","swing_lows":[98.5],"swing_highs":[104.5],"fresh":True,
                  "break_direction":None,"break_type":None,"retest_confirmed":False,"liquidity_sweep":None},
            "H1":{"trend":"BULLISH","swing_lows":[98.5],"swing_highs":[104.5],"fresh":True,
                  "break_direction":"BULLISH","break_type":"BOS","bars_since_break":1,
                  "retest_confirmed":True,"liquidity_sweep":None},
        }

    def test_h4_is_required(self):
        result=ChiefAnalyst().decide("EUR/USD",{"D1":self.frame,"H1":self.frame},
            {"ready":False},{},None,RiskAgent(),{},structure=self.structure)
        self.assertEqual(result["status"],"DATA_INSUFFICIENT")

    def test_misaligned_h4_structure_blocks_trend_setup(self):
        structure={k:dict(v) for k,v in self.structure.items()}
        structure["H4"]["trend"]="BEARISH"
        result=ChiefAnalyst().decide("EUR/USD",{"D1":self.frame,"H4":self.frame,"H1":self.frame},
            {"ready":False},{},None,RiskAgent(),{},structure=structure)
        self.assertEqual(result["status"],"NO_CONFIRMED_SETUP")

    def test_aligned_structure_and_h1_bos_retest_create_prealert(self):
        result=ChiefAnalyst().decide("EUR/USD",{"D1":self.frame,"H4":self.frame,"H1":self.frame},
            {"ready":False},{},None,RiskAgent(),{},structure=self.structure)
        self.assertEqual(result["status"],"TECHNICAL_PREALERT")
        self.assertEqual(result["setup_type"],"TREND_FOLLOWING")
        self.assertGreaterEqual(result["levels"]["rr_target"],2.5)


if __name__ == "__main__":
    unittest.main()
