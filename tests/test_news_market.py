import unittest
from unittest.mock import patch
from types import SimpleNamespace
from datetime import datetime, timedelta, timezone
import pandas as pd
from fia.market_agent import MarketAgent
from fia.news_agent import classify, NewsAgent

class NewsClassificationTests(unittest.TestCase):
    def test_us_inflation_news_is_high_impact(self):
        impact,assets,topics,stance=classify("Consumer Price Index increases more than expected","BLS")
        self.assertEqual(impact,"HIGH"); self.assertIn("USD",assets); self.assertNotIn("NZD",assets)
        self.assertEqual(stance,"NEUTRAL")
    def test_new_zealand_rate_decision_is_high_impact(self):
        impact,assets,_,_=classify("Reserve Bank of New Zealand rate decision","RBNZ")
        self.assertEqual(impact,"HIGH"); self.assertIn("NZD",assets)
    def test_explicit_hawkish_policy_language_sets_direction(self):
        impact,assets,_,stance=classify("Federal Reserve signals higher for longer interest rates","Federal Reserve")
        self.assertEqual(stance,"HAWKISH"); self.assertIn("USD",assets)
    def test_explicit_dovish_policy_language_sets_direction(self):
        _,assets,_,stance=classify("Bank of England signals rate cuts","Bank of England")
        self.assertEqual(stance,"DOVISH"); self.assertIn("GBP",assets)
    def test_irrelevant_press_release_is_low_priority(self):
        impact,assets,_,_=classify("Federal Reserve announces College Fed Challenge winners","Federal Reserve")
        self.assertEqual(impact,"LOW"); self.assertEqual(assets,[])
    def test_medium_macro_release(self):
        impact,assets,_,_=classify("Monthly retail sales report","Statistics agency")
        self.assertEqual(impact,"MEDIUM"); self.assertEqual(assets,[])
    def test_generic_minutes_word_is_not_high(self):
        impact,assets,_,_=classify("Japanese Government Bonds Held by the Bank of Japan","Bank of Japan")
        self.assertEqual(impact,"INFO"); self.assertEqual(assets,[])
    def test_non_macro_central_bank_agreement_is_not_high(self):
        impact,_,_,_=classify("ECB and Sveriges Riksbank conclude agreement for Sweden to join T2","ECB")
        self.assertEqual(impact,"INFO")
    def test_summary_can_identify_explicit_rate_decision(self):
        impact,assets,_,_=classify("Central bank publishes statement","Bank of England",
            "The Monetary Policy Committee announced its interest rate decision today.")
        self.assertEqual(impact,"HIGH"); self.assertIn("GBP",assets)

class MarketDataFreshnessTests(unittest.TestCase):
    def test_recent_completed_hourly_candle_is_fresh(self):
        now=datetime.now(timezone.utc); stamp=now.replace(minute=0,second=0,microsecond=0)-timedelta(hours=1)
        frame=pd.DataFrame({"close":[1.0]},index=pd.DatetimeIndex([stamp]))
        self.assertTrue(MarketAgent()._freshness(frame,"H1"))
    def test_old_hourly_candle_is_stale(self):
        stamp=datetime.now(timezone.utc)-timedelta(hours=8)
        frame=pd.DataFrame({"close":[1.0]},index=pd.DatetimeIndex([stamp]))
        self.assertFalse(MarketAgent()._freshness(frame,"H1"))

if __name__=="__main__": unittest.main()

class NewSafetyRegressionTests(unittest.TestCase):
    def test_h4_rejects_non_hour_aligned_four_observations(self):
        start = pd.Timestamp("2026-01-05 08:30:00", tz="UTC")
        idx = pd.date_range(start, periods=4, freq="h")
        frame = pd.DataFrame({"open":[1.0]*4,"high":[1.1]*4,"low":[0.9]*4,"close":[1.0]*4},index=idx)
        result = MarketAgent.build_h4(frame, now=pd.Timestamp("2026-01-05 13:00:00",tz="UTC"))
        self.assertTrue(result.empty)

    def test_news_not_ready_when_only_usd_source_is_available(self):
        fake = SimpleNamespace(bozo=False, entries=[], feed={"title":"Federal Reserve"})
        with patch("fia.news_agent.feedparser.parse", return_value=fake):
            result = NewsAgent().analyze()
        self.assertFalse(result["ready"])
        self.assertEqual(result["covered_currencies"], ["USD"])

    def test_news_ready_with_six_currencies_including_usd(self):
        def fake_parse(url, request_headers=None):
            titles = {
                "federalreserve":"Federal Reserve", "ecb.europa":"European Central Bank",
                "bankofcanada":"Bank of Canada", "rba.gov":"Reserve Bank of Australia",
                "bankofengland":"Bank of England", "boj.or":"Bank of Japan",
            }
            title = next((v for k,v in titles.items() if k in url), "Unknown")
            return SimpleNamespace(bozo=False, entries=[], feed={"title":title})
        with patch("fia.news_agent.feedparser.parse", side_effect=fake_parse):
            result = NewsAgent().analyze()
        self.assertTrue(result["ready"])
        self.assertEqual(result["coverage_count"], 6)
        self.assertIn("USD", result["covered_currencies"])

    def test_news_not_ready_without_usd_even_if_other_sources_work(self):
        titles = ["European Central Bank","Bank of Canada","Reserve Bank of Australia",
                  "Bank of England","Bank of Japan","Swiss National Bank",
                  "Reserve Bank of New Zealand","Unknown","Unknown"]
        fake_feeds = [SimpleNamespace(bozo=False,entries=[],feed={"title":t}) for t in titles]
        fake_urls = [f"https://feed{i}.example/rss" for i in range(9)]
        with patch("fia.news_agent.NEWS_FEEDS", fake_urls), \
             patch("fia.news_agent.feedparser.parse", side_effect=fake_feeds):
            result = NewsAgent().analyze()
        self.assertFalse(result["ready"])
        self.assertNotIn("USD", result["covered_currencies"])
