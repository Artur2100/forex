from datetime import datetime, timezone
import re
import feedparser
from .config import NEWS_FEEDS, NEWS_MAX_AGE_HOURS, NEWS_MAX_ITEMS, NEWS_MAX_ITEMS_PER_FEED

HIGH_RULES = (
    (r"\b(rate decision|interest rate decision|policy rate decision)\b", {"USD","EUR","GBP","CAD","AUD","JPY","CHF","NZD"}),
    (r"\b(fomc statement|fomc minutes|federal reserve rate decision|federal funds rate)\b", {"USD"}),
    (r"\b(ecb rate decision|monetary policy decision|bank of england rate decision|bank of japan rate decision|bank of canada rate decision|rba rate decision|snb rate decision|reserve bank of new zealand rate decision)\b", {"EUR","GBP","JPY","CAD","AUD","CHF","NZD"}),
    (r"\b(consumer price index|cpi (?:m/?m|y/?y|inflation)|core cpi|inflation rate)\b", {"USD","EUR","GBP","CAD","AUD","JPY","CHF"}),
    (r"\b(non[- ]farm payrolls|employment situation|unemployment rate|jobs report)\b", {"USD","EUR","GBP","CAD","AUD","JPY","CHF"}),
    (r"\b(core pce|personal consumption expenditures price index)\b", {"USD"}),
    (r"\b(gdp (?:growth|estimate|q/?q|annualized)|gross domestic product)\b", {"USD","EUR","GBP","CAD","AUD","JPY","CHF"}),
)
MEDIUM_RULES = (r"\b(retail sales|industrial production|pmi|purchasing managers index|trade balance|average hourly earnings|wage growth|consumer confidence|business confidence|house prices|jolts job openings)\b",)
LOW_VALUE_RULES = (r"\b(college fed challenge|award|winners|former employee|enforcement action|senior financial officers|survey results|procurement|tender|agreement to join)\b",)
SOURCE_ASSETS = {
    "federal reserve":{"USD"}, "bank of japan":{"JPY"}, "bank of england":{"GBP"},
    "bank of canada":{"CAD"}, "reserve bank of australia":{"AUD"},
    "swiss national bank":{"CHF"}, "european central bank":{"EUR"},
    "reserve bank of new zealand":{"NZD"},
}
# Direction is assigned only for explicit central-bank policy language, never generic news sentiment.
HAWKISH = (r"\b(hawkish|higher for longer|further rate hikes|additional rate increases|tighten monetary policy|tightening bias|raise interest rates|increase the policy rate)\b",)
DOVISH = (r"\b(dovish|rate cuts|cut interest rates|lower the policy rate|ease monetary policy|easing bias|monetary easing|begin rate reductions)\b",)

def _published(entry):
    for field in ("published_parsed", "updated_parsed", "created_parsed"):
        value = entry.get(field)
        if value:
            try:
                from calendar import timegm
                return datetime.fromtimestamp(timegm(value), tz=timezone.utc)
            except (TypeError, ValueError, OverflowError):
                pass
    return None

def classify(title, source="", summary=""):
    text = re.sub(r"\s+", " ", f"{title} {summary}").strip().lower()
    source_text = source.lower()
    if any(re.search(p, text, re.I) for p in LOW_VALUE_RULES):
        return "LOW", [], [], "NEUTRAL"
    impact, matched, assets = "INFO", [], set()
    for pattern, currencies in HIGH_RULES:
        if re.search(pattern, text, re.I):
            impact, matched = "HIGH", [pattern]
            assets.update(currencies)
            break
    if impact != "HIGH" and any(re.search(p, text, re.I) for p in MEDIUM_RULES):
        impact, matched = "MEDIUM", ["medium_tier_macro_topic"]
    if impact in ("HIGH", "MEDIUM"):
        for institution, currencies in SOURCE_ASSETS.items():
            if institution in source_text:
                assets.update(currencies)
    stance = "NEUTRAL"
    if any(re.search(p, text, re.I) for p in HAWKISH):
        stance = "HAWKISH"
    elif any(re.search(p, text, re.I) for p in DOVISH):
        stance = "DOVISH"
    if stance != "NEUTRAL":
        for institution, currencies in SOURCE_ASSETS.items():
            if institution in source_text:
                assets.update(currencies)
    return impact, sorted(assets), matched, stance

class NewsAgent:
    name = "News Intelligence Agent"
    def analyze(self):
        now, items, errors, seen, feed_status = datetime.now(timezone.utc), [], [], set(), []
        for url in NEWS_FEEDS:
            try:
                feed = feedparser.parse(url, request_headers={"User-Agent":"ForexIntelligenceAgent/1.0"})
                if getattr(feed, "bozo", False) and not feed.entries:
                    raise RuntimeError(str(feed.bozo_exception))
                source, accepted = feed.feed.get("title", url), 0
                for entry in feed.entries[:NEWS_MAX_ITEMS_PER_FEED]:
                    title, link = entry.get("title", "").strip(), entry.get("link", "")
                    if not title: continue
                    identity = link or title.lower()
                    if identity in seen: continue
                    published = _published(entry)
                    age = None if published is None else (now-published).total_seconds()/3600
                    if age is not None and (age < -2 or age > NEWS_MAX_AGE_HOURS): continue
                    seen.add(identity)
                    summary = re.sub(r"<[^>]+>", " ", entry.get("summary", ""))[:500]
                    impact, assets, matched, stance = classify(title, source, summary)
                    items.append({"title":title,"link":link,"published":published.isoformat() if published else entry.get("published",entry.get("updated","Unknown time")),
                                  "age_hours":round(age,1) if age is not None else None,"source":source,
                                  "impact":impact,"assets":assets,"matched_topics":matched,"stance":stance,"summary":summary})
                    accepted += 1
                feed_status.append({"source":source,"accepted":accepted,"ok":True})
            except Exception as exc:
                errors.append(f"{url}: {exc}")
                feed_status.append({"source":url,"accepted":0,"ok":False})
        rank={"HIGH":0,"MEDIUM":1,"INFO":2,"LOW":3}
        items.sort(key=lambda x:(rank[x["impact"]],x["age_hours"] if x["age_hours"] is not None else 99999))
        items=items[:NEWS_MAX_ITEMS]
        return {"ready":any(x["ok"] for x in feed_status),"items":items,"errors":errors,"feed_status":feed_status,
                "high_impact_count":sum(x["impact"]=="HIGH" for x in items),
                "medium_impact_count":sum(x["impact"]=="MEDIUM" for x in items),
                "directional_count":sum(x["stance"]!="NEUTRAL" for x in items),
                "coverage_note":"Official RSS monitoring. Directional bias is emitted only for explicit hawkish/dovish central-bank language; generic headlines are not directional."}
