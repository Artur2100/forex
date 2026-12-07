from .config import ECONOMIC_CALENDAR_VALIDATED, FINAL_SIGNALS_ENABLED, PREALERTS_ENABLED
from .quality_agent import score_signal
from .macro_agent import MacroContextAgent

class ChiefAnalyst:
    name = "Chief Trading Analyst"

    @staticmethod
    def _merged_structure(structure):
        return {"swing_lows":[v for tf in ("D1","H4","H1") for v in (structure.get(tf) or {}).get("swing_lows",[])],
                "swing_highs":[v for tf in ("D1","H4","H1") for v in (structure.get(tf) or {}).get("swing_highs",[])]}

    def decide(self, symbol, technical, news, macro, correlation, risk_agent, event_risk=None, structure=None):
        d1,h4,h1=(technical.get(k) for k in ("D1","H4","H1"))
        if not all((d1,h4,h1)):
            return {"status":"DATA_INSUFFICIENT","symbol":symbol,"reason":"D1, H4 or H1 indicator data unavailable"}
        if not all(x.get("valid") for x in (d1,h4,h1)):
            return {"status":"DATA_INVALID","symbol":symbol,"reason":"Indicator validation failed"}
        if not all(x.get("fresh") for x in (d1,h4,h1)):
            return {"status":"DATA_STALE","symbol":symbol,"reason":"Latest completed D1/H4/H1 candle is stale"}
        if not structure or not all(structure.get(k) for k in ("D1","H4","H1")):
            return {"status":"STRUCTURE_INSUFFICIENT","symbol":symbol,"reason":"Confirmed swing structure unavailable"}
        sd1,sh4,sh1=(structure[k] for k in ("D1","H4","H1"))
        if not all(x.get("fresh",False) for x in (sd1,sh4,sh1)):
            return {"status":"STRUCTURE_STALE","symbol":symbol,"reason":"Structure source candle is stale"}

        technical_direction=setup_type=None
        for trend,label in (("BULLISH","LONG"),("BEARISH","SHORT")):
            if sd1["trend"]==trend and sh4["trend"]==trend and sh1["break_direction"]==trend and sh1["retest_confirmed"] and sh1["break_type"] in ("BOS","BREAK"):
                technical_direction,setup_type=label,"TREND_FOLLOWING"; break
        if technical_direction is None:
            for trend,label in (("BULLISH","LONG"),("BEARISH","SHORT")):
                choch=sh4["break_type"]=="CHOCH" and sh4["break_direction"]==trend and sh4.get("bars_since_break") is not None and sh4["bars_since_break"]<=6
                retest=sh1["break_direction"]==trend and sh1["retest_confirmed"]
                sweep=sh1.get("liquidity_sweep")==trend or sh4.get("liquidity_sweep")==trend
                if choch and retest and sweep:
                    technical_direction,setup_type=label,"CONFIRMED_REVERSAL"; break
        if technical_direction is None:
            return {"status":"NO_CONFIRMED_SETUP","symbol":symbol,"reason":"No confirmed trend/reversal structure","structure":structure}

        macro_bias=MacroContextAgent.directional_bias(symbol,macro or {})
        macro_direction=macro_bias.get("direction")
        if macro_direction and macro_direction != technical_direction:
            return {"status":"DIRECTIONAL_CONFLICT","symbol":symbol,"direction":technical_direction,
                    "technical_direction":technical_direction,"macro_direction":macro_direction,
                    "macro_bias":macro_bias,"setup_type":setup_type,
                    "reason":"Фундаментальный уклон новостей противоречит техническому направлению; вход отклонён"}
        direction=technical_direction
        if event_risk and event_risk.get("blocked"):
            return {"status":"EVENT_RISK_BLOCK","symbol":symbol,"direction":direction,"setup_type":setup_type,
                    "reason":event_risk.get("reason","Calendar risk window active")}
        macro_risk=MacroContextAgent.risk_for_symbol(symbol,macro or {})
        if macro_risk["blocked"]:
            return {"status":"MACRO_NEWS_BLOCK","symbol":symbol,"direction":direction,"setup_type":setup_type,"reason":macro_risk["reason"]}

        slope="UP" if direction=="LONG" else "DOWN"
        if h4.get("ema_slope")!=slope or h1.get("ema_slope")!=slope:
            return {"status":"FILTERED","symbol":symbol,"direction":direction,"setup_type":setup_type,"reason":"H4/H1 EMA slope does not support structure"}
        adx,rsi=h1.get("adx"),h1.get("rsi")
        if adx is None or rsi is None or adx<15:
            return {"status":"FILTERED","symbol":symbol,"direction":direction,"setup_type":setup_type,"reason":"H1 momentum/ADX confirmation weak or unavailable"}
        if direction=="LONG" and not 48<=rsi<=72:
            return {"status":"FILTERED","symbol":symbol,"direction":direction,"setup_type":setup_type,"reason":"H1 RSI outside long confirmation range"}
        if direction=="SHORT" and not 28<=rsi<=52:
            return {"status":"FILTERED","symbol":symbol,"direction":direction,"setup_type":setup_type,"reason":"H1 RSI outside short confirmation range"}

        levels=risk_agent.provisional_levels(direction,h1["close"],h1["atr"],self._merged_structure(structure))
        if not levels:
            return {"status":"NO_VALID_STRUCTURE","symbol":symbol,"direction":direction,"setup_type":setup_type,
                    "reason":"Нет структурных SL/TP с фактическим R:R не ниже 1:2"}
        score=score_signal(direction,technical,levels,structure,setup_type,macro_bias=macro_bias)
        if not PREALERTS_ENABLED:
            return {"status":"WATCH_DISABLED","symbol":symbol}
        gate_open=ECONOMIC_CALENDAR_VALIDATED and FINAL_SIGNALS_ENABLED and news.get("ready",False) and macro.get("status")=="READY"
        return {"status":"FINAL_SIGNAL" if gate_open else "TECHNICAL_PREALERT","symbol":symbol,
                "direction":direction,"setup_type":setup_type,"d1":d1,"h4":h4,"h1":h1,"levels":levels,
                "quality_score":score,"structure":structure,"macro_bias":macro_bias,
                "reason":"Technical structure and macro/news direction aligned or macro neutral; calendar and risk checks passed." if gate_open
                         else "Technical setup confirmed; full news/calendar gate is not validated."}
