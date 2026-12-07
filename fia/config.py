SYMBOLS = {
    "EUR/USD": "EURUSD=X", "GBP/USD": "GBPUSD=X", "USD/JPY": "JPY=X",
    "AUD/USD": "AUDUSD=X", "USD/CAD": "CAD=X", "USD/CHF": "CHF=X",
    "NZD/USD": "NZDUSD=X", "EUR/GBP": "EURGBP=X", "EUR/JPY": "EURJPY=X",
    "GBP/JPY": "GBPJPY=X", "AUD/JPY": "AUDJPY=X", "GBP/CHF": "GBPCHF=X",
    "EUR/AUD": "EURAUD=X", "GBP/AUD": "GBPAUD=X", "AUD/NZD": "AUDNZD=X",
}
TIMEFRAMES = {"D1": {"interval": "1d", "period": "2y"}, "H1": {"interval": "1h", "period": "60d"}}
EMA_FAST, EMA_SLOW, RSI_PERIOD, ATR_PERIOD = 20, 50, 14, 14
NEWS_FEEDS = [
    "https://www.federalreserve.gov/feeds/press_all.xml",
    "https://www.ecb.europa.eu/rss/press.html",
    "https://www.bankofcanada.ca/content_type/press-releases/feed/",
    "https://www.rba.gov.au/rss/rss-cb-media-releases.xml",
    "https://www.bankofengland.co.uk/rss/news",
    "https://www.boj.or.jp/en/rss/whatsnew.xml",
    "https://www.rbnz.govt.nz/rss/news.xml",
    "https://www.bls.gov/feed/news_release/empsit.rss",
    "https://www.bls.gov/feed/news_release/cpi.rss",
]
NEWS_MAX_AGE_HOURS, NEWS_MAX_ITEMS_PER_FEED, NEWS_MAX_ITEMS = 96, 20, 40
CALENDAR_URL = "https://showmytrades.com/api/public/calendar/v1"
CALENDAR_FALLBACK_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
CALENDAR_CURRENCIES = ("USD", "EUR", "GBP", "JPY", "AUD", "CAD", "CHF", "NZD")
CALENDAR_DAYS_AHEAD = 7
ECONOMIC_CALENDAR_VALIDATED = True
FINAL_SIGNALS_ENABLED = True
PREALERTS_ENABLED = True
MIN_TREND_ALIGNMENT = 2
MIN_REWARD_RISK = 2.0
RISK_PER_TRADE_PCT = 1.0
# Macro direction is used only when there is explicit, currency-mapped official evidence.
MACRO_DIRECTION_MIN_SCORE = 2
SYMBOL_NUMBERS = {symbol: index for index, symbol in enumerate(SYMBOLS, start=1)}
