from datetime import datetime, timezone

CURRENCY_MAP = {
    "EUR/USD": {"EUR", "USD"}, "GBP/USD": {"GBP", "USD"},
    "USD/JPY": {"USD", "JPY"}, "AUD/USD": {"AUD", "USD"},
    "USD/CAD": {"USD", "CAD"}, "USD/CHF": {"USD", "CHF"},
    "NZD/USD": {"NZD", "USD"}, "EUR/GBP": {"EUR", "GBP"},
    "EUR/JPY": {"EUR", "JPY"}, "GBP/JPY": {"GBP", "JPY"},
    "AUD/JPY": {"AUD", "JPY"}, "GBP/CHF": {"GBP", "CHF"},
    "EUR/AUD": {"EUR", "AUD"}, "GBP/AUD": {"GBP", "AUD"},
    "AUD/NZD": {"AUD", "NZD"},
}

class MacroContextAgent:
    name = "Macro Context Agent"

    def analyze(self, news_result, calendar_result=None):
        now = datetime.now(timezone.utc)
        high_risk = []
        for item in news_result.get("items", []):
            if item.get("impact") != "HIGH":
                continue
            age = item.get("age_hours")
            if age is not None and 0 <= age <= 6:
                high_risk.append(item)
        blocked = sorted({currency for item in high_risk for currency in item.get("assets", [])})
        calendar_ready = bool(calendar_result and calendar_result.get("ready"))
        return {
            "status": "READY" if news_result.get("ready") and calendar_ready else "DEGRADED",
            "headline_count": len(news_result.get("items", [])),
            "high_impact_recent": len(high_risk),
            "blocked_currencies": blocked,
            "calendar_provider": (calendar_result or {}).get("provider"),
            "calendar_validated": calendar_ready,
            "conclusion": ("Recent official high-impact headlines are treated as a risk warning, not a directional forecast."
                           if high_risk else
                           "No recent mapped HIGH-impact RSS headline; macro context is non-directional."),
        }

    @staticmethod
    def risk_for_symbol(symbol, macro_result):
        relevant = CURRENCY_MAP.get(symbol, set()).intersection(
            macro_result.get("blocked_currencies", [])
        )
        if relevant:
            return {"blocked": True, "reason": "Свежая официальная HIGH-impact новость по " +
                    ", ".join(sorted(relevant))}
        return {"blocked": False, "reason": "Нет свежего HIGH-impact RSS риска для валют пары"}
