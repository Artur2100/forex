from .config import ECONOMIC_CALENDAR_VALIDATED, FINAL_SIGNALS_ENABLED, PREALERTS_ENABLED
from .quality_agent import score_signal

class ChiefAnalyst:
    name = "Chief Trading Analyst"
    MIN_SETUP_SCORE = 75

    @staticmethod
    def _merged_structure(structure):
        return {
            "swing_lows": [v for tf in ("D1", "H4", "H1") for v in (structure.get(tf) or {}).get("swing_lows", [])],
            "swing_highs": [v for tf in ("D1", "H4", "H1") for v in (structure.get(tf) or {}).get("swing_highs", [])],
        }

    def decide(self, symbol, technical, news, macro, correlation, risk_agent,
               event_risk=None, structure=None):
        d1, h4, h1 = technical.get("D1"), technical.get("H4"), technical.get("H1")
        if not d1 or not h4 or not h1:
            return {"status": "DATA_INSUFFICIENT", "symbol": symbol, "reason": "D1, H4 or H1 indicator data unavailable"}
        if not all(frame.get("valid") for frame in (d1, h4, h1)):
            return {"status": "DATA_INVALID", "symbol": symbol, "reason": "Indicator validation failed"}
        if not all(frame.get("fresh") for frame in (d1, h4, h1)):
            return {"status": "DATA_STALE", "symbol": symbol, "reason": "Latest completed D1/H4/H1 candle is stale"}
        if not structure or not all(structure.get(tf) for tf in ("D1", "H4", "H1")):
            return {"status": "STRUCTURE_INSUFFICIENT", "symbol": symbol, "reason": "Confirmed swing structure unavailable"}
        sd1, sh4, sh1 = (structure[k] for k in ("D1", "H4", "H1"))
        if not all(s.get("fresh", False) for s in (sd1, sh4, sh1)):
            return {"status": "STRUCTURE_STALE", "symbol": symbol, "reason": "Structure source candle is stale"}

        direction = setup_type = None
        for candidate, label in (("BULLISH", "LONG"), ("BEARISH", "SHORT")):
            if (sd1["trend"] == candidate and sh4["trend"] == candidate
                    and sh1["break_direction"] == candidate and sh1["retest_confirmed"]
                    and sh1["break_type"] in ("BOS", "BREAK")):
                direction, setup_type = label, "TREND_FOLLOWING"
                break
        if direction is None:
            for candidate, label in (("BULLISH", "LONG"), ("BEARISH", "SHORT")):
                choch = (sh4["break_type"] == "CHOCH" and sh4["break_direction"] == candidate
                         and sh4.get("bars_since_break") is not None and sh4["bars_since_break"] <= 6)
                retest = sh1["break_direction"] == candidate and sh1["retest_confirmed"]
                sweep = sh1.get("liquidity_sweep") == candidate or sh4.get("liquidity_sweep") == candidate
                if choch and retest and sweep:
                    direction, setup_type = label, "CONFIRMED_REVERSAL"
                    break
        if direction is None:
            return {"status": "NO_CONFIRMED_SETUP", "symbol": symbol,
                    "reason": "No aligned trend + H1 BOS retest or H4 CHoCH + H1 retest + liquidity sweep",
                    "structure": structure}

        if event_risk and event_risk.get("blocked"):
            return {"status": "EVENT_RISK_BLOCK", "symbol": symbol, "direction": direction,
                    "setup_type": setup_type, "reason": event_risk.get("reason", "Calendar risk window active")}
        if macro and macro.get("status") == "READY":
            from .macro_agent import MacroContextAgent
            macro_risk = MacroContextAgent.risk_for_symbol(symbol, macro)
            if macro_risk["blocked"]:
                return {"status": "MACRO_NEWS_BLOCK", "symbol": symbol, "direction": direction,
                        "setup_type": setup_type, "reason": macro_risk["reason"]}

        expected_slope = "UP" if direction == "LONG" else "DOWN"
        if h4.get("ema_slope") != expected_slope or h1.get("ema_slope") != expected_slope:
            return {"status": "FILTERED", "symbol": symbol, "direction": direction,
                    "setup_type": setup_type, "reason": "H4/H1 EMA slope does not support structural direction"}
        adx, rsi = h1.get("adx"), h1.get("rsi")
        if adx is None or rsi is None or adx < 15:
            return {"status": "FILTERED", "symbol": symbol, "direction": direction,
                    "setup_type": setup_type, "reason": "H1 momentum/ADX confirmation is weak or unavailable"}
        if direction == "LONG" and not (48 <= rsi <= 72):
            return {"status": "FILTERED", "symbol": symbol, "direction": direction,
                    "setup_type": setup_type, "reason": "H1 RSI is outside the long confirmation range"}
        if direction == "SHORT" and not (28 <= rsi <= 52):
            return {"status": "FILTERED", "symbol": symbol, "direction": direction,
                    "setup_type": setup_type, "reason": "H1 RSI is outside the short confirmation range"}

        levels = risk_agent.provisional_levels(direction, h1["close"], h1["atr"], self._merged_structure(structure))
        if not levels:
            return {"status": "NO_VALID_STRUCTURE", "symbol": symbol, "direction": direction,
                    "setup_type": setup_type, "reason": "No structural SL/TP pair meets minimum R:R 1:2.5"}
        quality_score = score_signal(direction, technical, levels, structure, setup_type)
        if quality_score < self.MIN_SETUP_SCORE:
            return {"status": "QUALITY_FILTERED", "symbol": symbol, "direction": direction,
                    "setup_type": setup_type, "quality_score": quality_score,
                    "reason": f"Setup score {quality_score}/100 is below {self.MIN_SETUP_SCORE}/100"}
        if not PREALERTS_ENABLED:
            return {"status": "WATCH_DISABLED", "symbol": symbol}
        gate_open = (ECONOMIC_CALENDAR_VALIDATED and FINAL_SIGNALS_ENABLED
                     and news.get("ready", False) and macro.get("status") == "READY")
        result = {
            "status": "FINAL_SIGNAL" if gate_open else "TECHNICAL_PREALERT",
            "symbol": symbol, "direction": direction, "setup_type": setup_type,
            "d1": d1, "h4": h4, "h1": h1, "levels": levels,
            "quality_score": quality_score, "structure": structure,
            "reason": "All point-in-time technical, structure, macro/news, calendar and risk checks passed."
                      if gate_open else
                      "Technical setup confirmed; final news/calendar/macro gate is not fully validated.",
        }
        return result
