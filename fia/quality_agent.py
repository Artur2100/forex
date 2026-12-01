def score_signal(direction, frames, levels, trigger=None):
    """Heuristic 0-100 setup-quality score; not a win-probability estimate."""
    d1, h4, h1 = (frames.get(k) or {} for k in ("D1", "H4", "H1"))
    score = 0

    # Multi-timeframe agreement and EMA slope quality.
    trends = [d1.get("trend"), h4.get("trend"), h1.get("trend")]
    if all(t == trends[0] and t in ("BULLISH", "BEARISH") for t in trends):
        score += 20
    expected = "UP" if direction == "LONG" else "DOWN"
    slope_count = sum((f or {}).get("ema_slope") == expected for f in (d1, h4, h1))
    score += round(15 * slope_count / 3)

    # Trend strength, momentum and directional RSI.
    adx = h1.get("adx") or 0
    score += min(15, max(0, round((adx - 15) / 2)))
    rsi = h1.get("rsi")
    if rsi is not None:
        if direction == "LONG":
            score += 10 if 52 <= rsi <= 68 else 6 if 50 <= rsi <= 72 else 0
        else:
            score += 10 if 32 <= rsi <= 48 else 6 if 28 <= rsi <= 50 else 0

    # Structural levels and reward/risk quality.
    if levels and levels.get("stop_loss") is not None and levels.get("take_profit") is not None:
        score += 20
    rr = (levels or {}).get("rr_target", 0) or 0
    score += min(20, max(0, round(8 + (rr - 2.5) * 8))) if rr >= 2.5 else 0

    # Reward a valid, non-extreme volatility regime using stop distance in ATR.
    atr = h1.get("atr") or 0
    entry = (levels or {}).get("entry_reference") or 0
    stop = (levels or {}).get("stop_loss")
    if atr > 0 and stop is not None and entry:
        stop_atr = abs(entry - stop) / atr
        if 0.75 <= stop_atr <= 2.5:
            score += 10
        elif 0.5 <= stop_atr <= 4:
            score += 5

    if trigger is not None:
        score = min(100, score + (10 if trigger else 0))
    return max(0, min(100, int(score)))


def score_day_signal(direction, h4, h1, m15, levels):
    """Heuristic 0-100 day-trading setup score; not a win-probability estimate."""
    score = 20
    expected = "UP" if direction == "LONG" else "DOWN"
    if h4.get("ema_slope") == expected and h1.get("ema_slope") == expected:
        score += 15
    adx = m15.get("adx") or 0
    score += min(15, max(0, round((adx - 18) / 2)))
    rsi = m15.get("rsi")
    if rsi is not None:
        good = 52 <= rsi <= 68 if direction == "LONG" else 32 <= rsi <= 48
        score += 10 if good else 5
    score += 20
    rr = (levels or {}).get("rr_target", 0) or 0
    score += min(20, max(0, round(8 + (rr - 2.5) * 8))) if rr >= 2.5 else 0
    atr = m15.get("atr") or 0
    entry, stop = (levels or {}).get("entry_reference"), (levels or {}).get("stop_loss")
    if atr > 0 and entry is not None and stop is not None:
        stop_atr = abs(entry - stop) / atr
        score += 10 if 0.75 <= stop_atr <= 2.5 else 5 if 0.5 <= stop_atr <= 4 else 0
    return max(0, min(100, int(score)))
