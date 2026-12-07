from .config import MACRO_DIRECTION_MIN_SCORE

CURRENCY_MAP = {
    "EUR/USD": ("EUR", "USD"), "GBP/USD": ("GBP", "USD"), "USD/JPY": ("USD", "JPY"),
    "AUD/USD": ("AUD", "USD"), "USD/CAD": ("USD", "CAD"), "USD/CHF": ("USD", "CHF"),
    "NZD/USD": ("NZD", "USD"), "EUR/GBP": ("EUR", "GBP"), "EUR/JPY": ("EUR", "JPY"),
    "GBP/JPY": ("GBP", "JPY"), "AUD/JPY": ("AUD", "JPY"), "GBP/CHF": ("GBP", "CHF"),
    "EUR/AUD": ("EUR", "AUD"), "GBP/AUD": ("GBP", "AUD"), "AUD/NZD": ("AUD", "NZD"),
}

class MacroContextAgent:
    name = "Macro Context & Currency Bias Agent"

    def analyze(self, news_result, calendar_result=None):
        scores, evidence, recent_high = {}, {}, []
        for item in news_result.get("items", []):
            age = item.get("age_hours")
            if item.get("impact") == "HIGH" and age is not None and 0 <= age <= 6:
                recent_high.append(item)
            stance = item.get("stance", "NEUTRAL")
            if stance not in ("HAWKISH", "DOVISH"):
                continue
            age = item.get("age_hours")
            # Directional evidence is deliberately time-decayed and limited to the last 72h.
            if age is None or age < 0 or age > 72:
                continue
            weight = 2 if age <= 24 else 1
            sign = 1 if stance == "HAWKISH" else -1
            for currency in item.get("assets", []):
                scores[currency] = scores.get(currency, 0) + sign * weight
                evidence.setdefault(currency, []).append({
                    "stance": stance, "title": item.get("title", ""),
                    "source": item.get("source", ""), "age_hours": age,
                })
        biases = {}
        for currency, score in scores.items():
            label = "BULLISH" if score >= MACRO_DIRECTION_MIN_SCORE else (
                "BEARISH" if score <= -MACRO_DIRECTION_MIN_SCORE else "NEUTRAL")
            biases[currency] = {"score": score, "bias": label, "evidence": evidence.get(currency, [])}
        calendar_ready = bool(calendar_result and calendar_result.get("ready"))
        return {
            "status": "READY" if news_result.get("ready") and calendar_ready else "DEGRADED",
            "currency_bias": biases,
            "blocked_currencies": sorted({c for item in recent_high for c in item.get("assets", [])}),
            "high_impact_recent": len(recent_high),
            "headline_count": len(news_result.get("items", [])),
            "calendar_provider": (calendar_result or {}).get("provider"),
            "calendar_validated": calendar_ready,
            "conclusion": self._conclusion(biases),
            "method": "Explicit hawkish/dovish official-source language only; no direction inferred from headline sentiment or forecast values.",
        }

    @staticmethod
    def _conclusion(biases):
        directional = [f"{c}: {v['bias']} ({v['score']:+d})" for c, v in sorted(biases.items()) if v["bias"] != "NEUTRAL"]
        return "; ".join(directional) if directional else "Нет достаточных явных официальных hawkish/dovish сигналов; фундаментальный уклон нейтральный."

    @staticmethod
    def risk_for_symbol(symbol, macro_result):
        relevant = set(CURRENCY_MAP.get(symbol, ())).intersection(macro_result.get("blocked_currencies", []))
        return {"blocked": bool(relevant), "reason": "Свежая официальная HIGH-impact новость по " + ", ".join(sorted(relevant)) if relevant else "Нет свежего HIGH-impact риска"}

    @staticmethod
    def directional_bias(symbol, macro_result):
        base, quote = CURRENCY_MAP.get(symbol, (None, None))
        biases = macro_result.get("currency_bias", {})
        base_bias = biases.get(base, {}).get("bias", "NEUTRAL")
        quote_bias = biases.get(quote, {}).get("bias", "NEUTRAL")
        if base_bias == "BULLISH" and quote_bias == "BEARISH":
            return {"direction": "LONG", "strength": "STRONG", "base": base_bias, "quote": quote_bias}
        if base_bias == "BEARISH" and quote_bias == "BULLISH":
            return {"direction": "SHORT", "strength": "STRONG", "base": base_bias, "quote": quote_bias}
        if base_bias == "BULLISH" and quote_bias != "BULLISH":
            return {"direction": "LONG", "strength": "MODERATE", "base": base_bias, "quote": quote_bias}
        if base_bias == "BEARISH" and quote_bias != "BEARISH":
            return {"direction": "SHORT", "strength": "MODERATE", "base": base_bias, "quote": quote_bias}
        if quote_bias == "BULLISH" and base_bias == "NEUTRAL":
            return {"direction": "SHORT", "strength": "MODERATE", "base": base_bias, "quote": quote_bias}
        if quote_bias == "BEARISH" and base_bias == "NEUTRAL":
            return {"direction": "LONG", "strength": "MODERATE", "base": base_bias, "quote": quote_bias}
        return {"direction": None, "strength": "NEUTRAL", "base": base_bias, "quote": quote_bias}
