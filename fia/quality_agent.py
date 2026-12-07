def score_signal(direction, frames, levels, structure=None, setup_type=None):
    """Heuristic setup-quality score, not a probability or expected win rate."""
    structure = structure or {}
    d1, h4, h1 = (structure.get(k) or {} for k in ("D1", "H4", "H1"))
    t1, t4, th = (frames.get(k) or {} for k in ("D1", "H4", "H1"))
    expected_trend = "BULLISH" if direction == "LONG" else "BEARISH"
    expected_slope = "UP" if direction == "LONG" else "DOWN"
    score = 0
    if d1.get("trend") == expected_trend: score += 10
    if h4.get("trend") == expected_trend: score += 15
    if h1.get("trend") == expected_trend: score += 5
    if h1.get("break_direction") == expected_trend: score += 10
    if h1.get("retest_confirmed"): score += 20
    if h1.get("break_type") == "BOS": score += 5
    if setup_type == "CONFIRMED_REVERSAL":
        if h4.get("break_type") == "CHOCH" and h4.get("break_direction") == expected_trend: score += 5
        if h1.get("liquidity_sweep") == expected_trend or h4.get("liquidity_sweep") == expected_trend: score += 5
    slope_count = sum((f or {}).get("ema_slope") == expected_slope for f in (t4, th))
    score += 5 * slope_count
    adx = (th or {}).get("adx") or 0
    score += 5 if adx >= 20 else 2 if adx >= 15 else 0
    rsi = (th or {}).get("rsi")
    if rsi is not None:
        good = 50 <= rsi <= 70 if direction == "LONG" else 30 <= rsi <= 50
        score += 5 if good else 0
    rr = (levels or {}).get("rr_target") or 0
    if rr >= 3.0: score += 10
    elif rr >= 2.5: score += 7
    if levels and levels.get("stop_loss") is not None and levels.get("take_profit") is not None: score += 10
    return max(0, min(100, int(score)))


def score_day_signal(direction, h4, h1, m15, levels):
    """Heuristic 0-100 day-trading setup score; not a win-probability estimate."""
    score = 20
    expected = "UP" if direction == "LONG" else "DOWN"
    if h4.get("ema_slope") == expected and h1.get("ema_slope") == expected: score += 15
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
