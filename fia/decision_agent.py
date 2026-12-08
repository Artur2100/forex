from .config import ECONOMIC_CALENDAR_VALIDATED, FINAL_SIGNALS_ENABLED, PREALERTS_ENABLED
from .quality_agent import score_signal
from .macro_agent import MacroContextAgent
from .setup_agent import SetupAgent


class ChiefAnalyst:
    name = "Chief Trading Analyst"

    @staticmethod
    def _risk_structure(structure):
        """Keep timeframe provenance: H4 for SL, D1/H4 for TP."""
        return {"D1": structure.get("D1") or {}, "H4": structure.get("H4") or {}}

    @staticmethod
    def _pullback_direction(technical, structure):
        """Detect a completed H1 EMA-zone rejection in the H4 structural direction."""
        d1, h4, h1 = (technical.get(k) for k in ("D1", "H4", "H1"))
        sd1, sh4, sh1 = (structure.get(k) for k in ("D1", "H4", "H1"))
        if not all((d1, h4, h1, sd1, sh4, sh1)):
            return None
        for trend, direction, slope in (("BULLISH", "LONG", "UP"), ("BEARISH", "SHORT", "DOWN")):
            opposite = "BEARISH" if trend == "BULLISH" else "BULLISH"
            if sh4.get("trend") != trend or sd1.get("trend") == opposite or h4.get("ema_slope") != slope:
                continue
            close, fast, slow = h1.get("close"), h1.get("ema_fast"), h1.get("ema_slow")
            atr, rsi, adx = h1.get("atr"), h1.get("rsi"), h1.get("adx")
            if any(v is None for v in (close, fast, slow, atr, rsi, adx)) or atr <= 0 or adx < 12:
                continue
            op, hi, lo, cl = (sh1.get(k) for k in ("last_open", "last_high", "last_low", "last_close"))
            if any(v is None for v in (op, hi, lo, cl)):
                continue
            tolerance = atr * 0.10
            if direction == "LONG":
                touched, reaction = lo <= max(fast, slow) + tolerance, cl > op and cl > fast
                momentum, not_extended = 40 <= rsi <= 75, close <= fast + atr * 1.2
            else:
                touched, reaction = hi >= min(fast, slow) - tolerance, cl < op and cl < fast
                momentum, not_extended = 25 <= rsi <= 60, close >= fast - atr * 1.2
            if touched and reaction and momentum and not_extended:
                return direction
        return None

    def decide(self, symbol, technical, news, macro, correlation, risk_agent,
               event_risk=None, structure=None, frames=None):
        d1, h4, h1 = (technical.get(k) for k in ("D1", "H4", "H1"))
        if not all((d1, h4, h1)):
            return {"status": "DATA_INSUFFICIENT", "symbol": symbol, "reason": "D1, H4 or H1 indicator data unavailable"}
        if not all(x.get("valid") for x in (d1, h4, h1)):
            return {"status": "DATA_INVALID", "symbol": symbol, "reason": "Indicator validation failed"}
        if not all(x.get("fresh") for x in (d1, h4, h1)):
            return {"status": "DATA_STALE", "symbol": symbol, "reason": "Latest completed D1/H4/H1 candle is stale"}
        if not structure or not all(structure.get(k) for k in ("D1", "H4", "H1")):
            return {"status": "STRUCTURE_INSUFFICIENT", "symbol": symbol, "reason": "Confirmed swing structure unavailable"}
        if not all(x.get("fresh", False) for x in (structure["D1"], structure["H4"], structure["H1"])):
            return {"status": "STRUCTURE_STALE", "symbol": symbol, "reason": "Structure source candle is stale"}

        technical_direction = setup_type = None
        for trend, label in (("BULLISH", "LONG"), ("BEARISH", "SHORT")):
            if (structure["D1"]["trend"] == trend and structure["H4"]["trend"] == trend
                    and structure["H1"]["break_direction"] == trend
                    and structure["H1"]["retest_confirmed"]
                    and structure["H1"]["break_type"] in ("BOS", "BREAK")):
                technical_direction, setup_type = label, "TREND_FOLLOWING"
                break
        if technical_direction is None:
            pullback_direction = self._pullback_direction(technical, structure)
            if pullback_direction:
                technical_direction, setup_type = pullback_direction, "PULLBACK_CONTINUATION"
        setup_meta = {}
        if technical_direction is None:
            technical_direction, setup_type, setup_meta = SetupAgent.detect(frames, technical, structure)
        if technical_direction is None:
            return {"status": "NO_CONFIRMED_SETUP", "symbol": symbol,
                    "reason": "No confirmed trend, pullback, liquidity sweep/reclaim, volatility breakout, session breakout or range setup",
                    "structure": structure}

        macro_bias = MacroContextAgent.directional_bias(symbol, macro or {})
        macro_direction = macro_bias.get("direction")
        if macro_direction and macro_direction != technical_direction:
            return {"status": "DIRECTIONAL_CONFLICT", "symbol": symbol, "direction": technical_direction,
                    "technical_direction": technical_direction, "macro_direction": macro_direction,
                    "macro_bias": macro_bias, "setup_type": setup_type,
                    "reason": "Фундаментальный уклон новостей противоречит техническому направлению; вход отклонён"}
        if event_risk and event_risk.get("blocked"):
            return {"status": "EVENT_RISK_BLOCK", "symbol": symbol, "direction": technical_direction,
                    "setup_type": setup_type, "reason": event_risk.get("reason", "Calendar risk window active")}
        macro_risk = MacroContextAgent.risk_for_symbol(symbol, macro or {})
        if macro_risk["blocked"]:
            return {"status": "MACRO_NEWS_BLOCK", "symbol": symbol, "direction": technical_direction,
                    "setup_type": setup_type, "reason": macro_risk["reason"]}

        slope = "UP" if technical_direction == "LONG" else "DOWN"
        core_setup = setup_type in ("TREND_FOLLOWING", "PULLBACK_CONTINUATION")
        if setup_type == "TREND_FOLLOWING" and (h4.get("ema_slope") != slope or h1.get("ema_slope") != slope):
            return {"status": "FILTERED", "symbol": symbol, "direction": technical_direction,
                    "setup_type": setup_type, "reason": "H4/H1 EMA slope does not support trend"}
        adx, rsi = h1.get("adx"), h1.get("rsi")
        min_adx = {"TREND_FOLLOWING": 15, "PULLBACK_CONTINUATION": 12,
                   "VOLATILITY_BREAKOUT": 16, "SESSION_BREAKOUT": 14, "RANGE_TRADING": 0,\n                   "LIQUIDITY_SWEEP_RECLAIM": 0}.get(setup_type, 15)
        if adx is None or rsi is None or adx < min_adx:
            return {"status": "FILTERED", "symbol": symbol, "direction": technical_direction,
                    "setup_type": setup_type, "reason": "H1 momentum/ADX confirmation weak or unavailable"}
        if core_setup:
            long_rsi = (40, 75) if setup_type == "PULLBACK_CONTINUATION" else (48, 72)
            short_rsi = (25, 60) if setup_type == "PULLBACK_CONTINUATION" else (28, 52)
            if technical_direction == "LONG" and not long_rsi[0] <= rsi <= long_rsi[1]:
                return {"status": "FILTERED", "symbol": symbol, "direction": technical_direction,
                        "setup_type": setup_type, "reason": "H1 RSI outside long confirmation range"}
            if technical_direction == "SHORT" and not short_rsi[0] <= rsi <= short_rsi[1]:
                return {"status": "FILTERED", "symbol": symbol, "direction": technical_direction,
                        "setup_type": setup_type, "reason": "H1 RSI outside short confirmation range"}

        setup_risk_pct = None if setup_type == "TREND_FOLLOWING" else 0.5
        levels = risk_agent.provisional_levels(
            technical_direction, h1["close"], h1["atr"], self._risk_structure(structure),
            risk_pct=setup_risk_pct, symbol=symbol,
        )
        if not levels:
            return {"status": "NO_VALID_STRUCTURE", "symbol": symbol, "direction": technical_direction,
                    "setup_type": setup_type,
                    "reason": "Нет структурных SL/TP с чистым расчётным R:R не ниже 1:2 после издержек"}
        confluence_bonus, confluence_hits, confluence_total = SetupAgent.confluence_bonus(
            technical_direction, technical, structure, macro_bias)
        score = score_signal(technical_direction, technical, levels, structure, setup_type,
                             macro_bias=macro_bias, confluence_bonus=confluence_bonus)
        if not PREALERTS_ENABLED:
            return {"status": "WATCH_DISABLED", "symbol": symbol}
        gate_open = ECONOMIC_CALENDAR_VALIDATED and FINAL_SIGNALS_ENABLED and news.get("ready", False) and macro.get("status") == "READY"
        return {"status": "FINAL_SIGNAL" if gate_open else "TECHNICAL_PREALERT",
                "symbol": symbol, "direction": technical_direction, "setup_type": setup_type,
                "d1": d1, "h4": h4, "h1": h1, "levels": levels,
                "quality_score": score, "structure": structure, "macro_bias": macro_bias,
                "setup_meta": setup_meta, "confluence_bonus": confluence_bonus,
                "confluence_hits": confluence_hits, "confluence_total": confluence_total,
                "reason": "Technical structure and macro/news direction aligned or macro neutral; calendar and risk checks passed."
                          if gate_open else "Technical setup confirmed; full news/calendar gate is not validated."}
