from datetime import datetime, timezone

import numpy as np
import pandas as pd


class StructureAgent:
    """Non-repainting market-structure analysis on completed OHLC candles."""
    PIVOT_WINDOW = 3
    LOOKBACK = 8

    @staticmethod
    def _closed_frame(frame, timeframe, as_of=None):
        if frame is None or frame.empty:
            return pd.DataFrame()
        x = frame.copy().sort_index()
        idx = pd.DatetimeIndex(x.index)
        x.index = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
        x = x[~x.index.duplicated(keep="last")]
        now = pd.Timestamp(as_of or datetime.now(timezone.utc))
        if now.tzinfo is None:
            now = now.tz_localize('UTC')
        else:
            now = now.tz_convert('UTC')
        if timeframe == "D1":
            if as_of is not None:
                cutoff = now.floor("D") - pd.Timedelta(days=1)
                return x.loc[x.index <= cutoff]
            return x.iloc[:-1] if len(x) > 1 else x.iloc[:0]
        if timeframe == "H4":
            return x.loc[x.index <= now.floor("4h") - pd.Timedelta(hours=4)]
        if timeframe == "H1":
            return x.loc[x.index <= now.floor("h") - pd.Timedelta(hours=1)]
        raise ValueError(f"Unsupported timeframe: {timeframe}")

    def analyze_frame(self, frame, timeframe, as_of=None):
        x = self._closed_frame(frame, timeframe, as_of=as_of)
        if len(x) < 30:
            raise ValueError(f"Not enough completed {timeframe} candles for structure analysis")
        for col in ("open", "high", "low", "close"):
            x[col] = pd.to_numeric(x[col], errors="coerce")
        x = x.dropna(subset=["open", "high", "low", "close"])
        if len(x) < 30:
            raise ValueError(f"Not enough valid {timeframe} candles")

        tr = pd.concat([x["high"] - x["low"],
                        (x["high"] - x["close"].shift(1)).abs(),
                        (x["low"] - x["close"].shift(1)).abs()], axis=1).max(axis=1)
        atr = float(tr.ewm(alpha=1 / 14, adjust=False).mean().iloc[-1])
        if not np.isfinite(atr) or atr <= 0:
            raise ValueError(f"Invalid {timeframe} ATR")

        lows, highs = [], []
        w = self.PIVOT_WINDOW
        for i in range(max(w, len(x) - 180), len(x) - w):
            segment, row = x.iloc[i-w:i+w+1], x.iloc[i]
            if row["low"] == segment["low"].min() and (segment["low"] == row["low"]).sum() == 1:
                lows.append({"price": float(row["low"]), "position": i})
            if row["high"] == segment["high"].max() and (segment["high"] == row["high"]).sum() == 1:
                highs.append({"price": float(row["high"]), "position": i})

        trend = "NEUTRAL"
        if len(highs) >= 2 and len(lows) >= 2:
            hh, hl = highs[-1]["price"] > highs[-2]["price"], lows[-1]["price"] > lows[-2]["price"]
            lh, ll = highs[-1]["price"] < highs[-2]["price"], lows[-1]["price"] < lows[-2]["price"]
            if hh and hl: trend = "BULLISH"
            elif lh and ll: trend = "BEARISH"

        close, last = x["close"], x.iloc[-1]
        recent_start = max(1, len(x) - self.LOOKBACK - 1)
        candidates = ([("BULLISH", highs[-1])] if highs else []) + ([("BEARISH", lows[-1])] if lows else [])
        events = []
        for direction, pivot in candidates:
            level, pivot_pos = pivot["price"], pivot["position"]
            for j in range(max(recent_start, pivot_pos + 1), len(x)):
                before, after = float(close.iloc[j-1]), float(close.iloc[j])
                crossed = before <= level and after > level if direction == "BULLISH" else before >= level and after < level
                if crossed:
                    kind = "BOS" if (trend == "BULLISH" and direction == "BULLISH") or (trend == "BEARISH" and direction == "BEARISH") else "CHOCH" if trend in ("BULLISH", "BEARISH") else "BREAK"
                    events.append((j, {"direction": direction, "type": kind, "level": float(level),
                                       "bars_since_break": len(x) - 1 - j}))
        event = max(events, key=lambda item: item[0])[1] if events else None

        retest_confirmed = False
        if event and event["bars_since_break"] >= 1:
            level, tolerance = event["level"], atr * 0.35
            touched = float(last["low"]) <= level + tolerance and float(last["high"]) >= level - tolerance
            if event["direction"] == "BULLISH":
                retest_confirmed = touched and float(last["close"]) > level and float(last["close"]) > float(last["open"])
            else:
                retest_confirmed = touched and float(last["close"]) < level and float(last["close"]) < float(last["open"])

        sweeps = []
        if lows and float(last["low"]) < lows[-1]["price"] - atr * 0.05 and float(last["close"]) > lows[-1]["price"]:
            sweeps.append("BULLISH")
        if highs and float(last["high"]) > highs[-1]["price"] + atr * 0.05 and float(last["close"]) < highs[-1]["price"]:
            sweeps.append("BEARISH")
        liquidity_sweep = sweeps[0] if len(sweeps) == 1 else None

        return {
            "timeframe": timeframe, "trend": trend,
            "swing_lows": [p["price"] for p in lows[-12:]],
            "swing_highs": [p["price"] for p in highs[-12:]],
            "last_close": float(last["close"]), "last_open": float(last["open"]),
            "last_high": float(last["high"]), "last_low": float(last["low"]), "atr": atr,
            "break_direction": event["direction"] if event else None,
            "break_type": event["type"] if event else None,
            "break_level": event["level"] if event else None,
            "bars_since_break": event["bars_since_break"] if event else None,
            "retest_confirmed": bool(retest_confirmed), "liquidity_sweep": liquidity_sweep,
            "last_bar_time": x.index[-1].isoformat(),
            "fresh": bool(frame.attrs.get("is_fresh", True)),
        }

    def analyze(self, frames, as_of=None):
        result, errors = {}, {}
        for timeframe in ("D1", "H4", "H1"):
            try:
                result[timeframe] = self.analyze_frame(frames.get(timeframe), timeframe, as_of=as_of)
            except Exception as exc:
                errors[timeframe] = str(exc)
        return result, errors
