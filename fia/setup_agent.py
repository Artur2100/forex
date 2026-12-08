from datetime import datetime, timezone

import pandas as pd


class SetupAgent:
    """Experimental H1 setup detectors using completed candles only."""

    @staticmethod
    def _closed_h1(frame):
        if frame is None or frame.empty:
            return None
        x = frame.copy().sort_index()
        idx = pd.DatetimeIndex(x.index)
        idx = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
        x.index = idx
        cutoff = pd.Timestamp(datetime.now(timezone.utc)).floor("h") - pd.Timedelta(hours=1)
        x = x.loc[x.index <= cutoff].dropna(subset=["open", "high", "low", "close"])
        return x if len(x) >= 60 else None

    @staticmethod
    def _atr_series(x):
        prev = x["close"].shift(1)
        tr = pd.concat([(x["high"] - x["low"]), (x["high"] - prev).abs(),
                        (x["low"] - prev).abs()], axis=1).max(axis=1)
        return tr.ewm(alpha=1 / 14, adjust=False).mean()

    @classmethod
    def detect(cls, frames, technical, structure):
        """Return (direction, setup_type, evidence) or (None, None, {})."""
        x = cls._closed_h1((frames or {}).get("H1"))
        h1 = (technical or {}).get("H1") or {}
        h4s = (structure or {}).get("H4") or {}
        if x is None or not h1:
            return None, None, {}

        atrs = cls._atr_series(x)
        atr = float(atrs.iloc[-1])
        if not atr or pd.isna(atr):
            return None, None, {}
        last = x.iloc[-1]
        prior = x.iloc[:-1]
        close, op, high, low = map(float, (last["close"], last["open"], last["high"], last["low"]))
        adx = h1.get("adx")
        rsi = h1.get("rsi")
        evidence = {}

        # 0) Liquidity sweep & reclaim: wick through a confirmed swing, then close back beyond it.
        h1s = (structure or {}).get("H1") or {}
        sweep = h1s.get("liquidity_sweep")
        swing_lows = h1s.get("swing_lows") or []
        swing_highs = h1s.get("swing_highs") or []
        if sweep == "BULLISH" and swing_lows:
            level = float(swing_lows[-1])
            lower_wick = min(op, close) - low
            if low < level - atr * 0.05 and close > level and close > op and lower_wick >= atr * 0.15:
                return "LONG", "LIQUIDITY_SWEEP_RECLAIM", {
                    "sweep": "BELOW_SWING_LOW", "swept_level": level,
                    "wick_atr": round(lower_wick / atr, 2),
                    "note": "H1 swept a confirmed swing low and reclaimed it with a bullish close"}
        if sweep == "BEARISH" and swing_highs:
            level = float(swing_highs[-1])
            upper_wick = high - max(op, close)
            if high > level + atr * 0.05 and close < level and close < op and upper_wick >= atr * 0.15:
                return "SHORT", "LIQUIDITY_SWEEP_RECLAIM", {
                    "sweep": "ABOVE_SWING_HIGH", "swept_level": level,
                    "wick_atr": round(upper_wick / atr, 2),
                    "note": "H1 swept a confirmed swing high and reclaimed it with a bearish close"}

        # 1) Volatility breakout: compression must precede the breakout candle.
        if len(prior) >= 55 and adx is not None and adx >= 16:
            atr_short = float(atrs.iloc[-13:-1].mean())
            atr_base = float(atrs.iloc[-49:-13].mean())
            ceiling = float(prior["high"].iloc[-20:].max())
            floor = float(prior["low"].iloc[-20:].min())
            body = abs(close - op)
            compressed = atr_base > 0 and atr_short / atr_base <= 0.78
            if compressed and body >= 0.45 * atr:
                if close > ceiling and close > op:
                    return "LONG", "VOLATILITY_BREAKOUT", {
                        "compression": round(atr_short / atr_base, 2), "range_level": ceiling,
                        "note": "H1 volatility compression followed by confirmed close above 20-bar range"}
                if close < floor and close < op:
                    return "SHORT", "VOLATILITY_BREAKOUT", {
                        "compression": round(atr_short / atr_base, 2), "range_level": floor,
                        "note": "H1 volatility compression followed by confirmed close below 20-bar range"}

        # 2) Session breakout: Asian range in UTC, breakout in London/NY windows.
        stamp = x.index[-1]
        hour = int(stamp.hour)
        if (7 <= hour <= 11 or 13 <= hour <= 16) and adx is not None and adx >= 14:
            same_day = x.loc[x.index.date == stamp.date()]
            asian = same_day.loc[(same_day.index.hour >= 0) & (same_day.index.hour < 7)]
            if len(asian) >= 4:
                asian_high = float(asian["high"].max())
                asian_low = float(asian["low"].min())
                if op <= asian_high and close > asian_high + atr * 0.03:
                    return "LONG", "SESSION_BREAKOUT", {
                        "session": "London/NY UTC", "range_high": asian_high, "range_low": asian_low,
                        "note": "Completed H1 candle broke above the same-day Asian range"}
                if op >= asian_low and close < asian_low - atr * 0.03:
                    return "SHORT", "SESSION_BREAKOUT", {
                        "session": "London/NY UTC", "range_high": asian_high, "range_low": asian_low,
                        "note": "Completed H1 candle broke below the same-day Asian range"}

        # 3) Range trading: fade a rejected 24-bar boundary only in a neutral/weak-trend regime.
        if len(prior) >= 30 and h4s.get("trend") == "NEUTRAL" and adx is not None and adx <= 20 and rsi is not None:
            ceiling = float(prior["high"].iloc[-24:].max())
            floor = float(prior["low"].iloc[-24:].min())
            body = max(abs(close - op), atr * 0.03)
            lower_wick = min(op, close) - low
            upper_wick = high - max(op, close)
            if low <= floor + atr * 0.15 and close > floor and close > op and lower_wick >= body * 1.1 and rsi <= 48:
                return "LONG", "RANGE_TRADING", {
                    "range_high": ceiling, "range_low": floor,
                    "note": "Bullish rejection from the lower 24-bar range boundary"}
            if high >= ceiling - atr * 0.15 and close < ceiling and close < op and upper_wick >= body * 1.1 and rsi >= 52:
                return "SHORT", "RANGE_TRADING", {
                    "range_high": ceiling, "range_low": floor,
                    "note": "Bearish rejection from the upper 24-bar range boundary"}

        return None, None, {}

    @staticmethod
    def confluence_bonus(direction, technical, structure, macro_bias=None):
        """Additive evidence score; never a setup or a rejection gate."""
        trend = "BULLISH" if direction == "LONG" else "BEARISH"
        slope = "UP" if direction == "LONG" else "DOWN"
        h4s = (structure or {}).get("H4") or {}
        h1s = (structure or {}).get("H1") or {}
        h4 = (technical or {}).get("H4") or {}
        h1 = (technical or {}).get("H1") or {}
        checks = [
            h4s.get("trend") == trend,
            h4.get("ema_slope") == slope,
            h1.get("ema_slope") == slope,
            bool(h1.get("adx") is not None and h1.get("adx") >= 20),
            h1s.get("break_direction") == trend or h1s.get("retest_confirmed") is True\n            or h1s.get("liquidity_sweep") == trend,
            (macro_bias or {}).get("direction") == direction,
        ]
        hits = sum(bool(v) for v in checks)
        return min(12, hits * 2), hits, len(checks)
