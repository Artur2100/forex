def score_signal(direction, frames, levels, structure=None, setup_type=None, macro_bias=None, confluence_bonus=0):
    """0-100 heuristic quality display, never a rejection threshold or win probability."""
    structure=structure or {}
    d1,h4,h1=(structure.get(k) or {} for k in ("D1","H4","H1"))
    t1,t4,th=(frames.get(k) or {} for k in ("D1","H4","H1"))
    trend="BULLISH" if direction=="LONG" else "BEARISH"
    slope="UP" if direction=="LONG" else "DOWN"
    score=0
    score += 10 if d1.get("trend")==trend else 0
    score += 15 if h4.get("trend")==trend else 0
    score += 5 if h1.get("trend")==trend else 0
    score += 10 if h1.get("break_direction")==trend else 0
    score += 20 if h1.get("retest_confirmed") else 0
    score += 5 if h1.get("break_type")=="BOS" else 0
    if setup_type=="CONFIRMED_REVERSAL":
        score += 5 if h4.get("break_type")=="CHOCH" and h4.get("break_direction")==trend else 0
        score += 5 if h1.get("liquidity_sweep")==trend or h4.get("liquidity_sweep")==trend else 0
    score += 5*sum((x or {}).get("ema_slope")==slope for x in (t4,th))
    adx=(th or {}).get("adx") or 0
    score += 5 if adx>=20 else 2 if adx>=15 else 0
    rsi=(th or {}).get("rsi")
    if rsi is not None and (50<=rsi<=70 if direction=="LONG" else 30<=rsi<=50): score+=5
    rr=(levels or {}).get("rr_target") or 0
    score += 10 if rr>=3 else 7 if rr>=2 else 0
    if levels and levels.get("stop_loss") is not None and levels.get("take_profit") is not None: score+=5
    macro_direction=(macro_bias or {}).get("direction")
    if macro_direction==direction: score+=10
    elif macro_direction is None: score+=5
    score += max(0, min(12, int(confluence_bonus or 0)))
    return max(0,min(100,int(score)))

def score_day_signal(direction,h4,h1,m15,levels):
    score=20
    expected="UP" if direction=="LONG" else "DOWN"
    if h4.get("ema_slope")==expected and h1.get("ema_slope")==expected: score+=15
    adx=m15.get("adx") or 0
    score+=min(15,max(0,round((adx-18)/2)))
    rsi=m15.get("rsi")
    if rsi is not None: score+=10 if (52<=rsi<=68 if direction=="LONG" else 32<=rsi<=48) else 5
    score+=20
    rr=(levels or {}).get("rr_target",0) or 0
    score+=min(20,max(0,round(8+(rr-2.0)*8))) if rr>=2.0 else 0
    atr=m15.get("atr") or 0
    entry,stop=(levels or {}).get("entry_reference"),(levels or {}).get("stop_loss")
    if atr>0 and entry is not None and stop is not None:
        distance=abs(entry-stop)/atr
        score+=10 if .75<=distance<=2.5 else 5 if .5<=distance<=4 else 0
    return max(0,min(100,int(score)))
