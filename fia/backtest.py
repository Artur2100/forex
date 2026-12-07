"""Point-in-time historical replay for the v2/v3 swing setup.

Yahoo Finance H1 history is limited; this first run uses the configured 60-day H1 window.
The engine enters at the next H1 open, resolves same-bar SL/TP ambiguity against the
trader (SL first), charges a configurable round-trip spread estimate, and never uses
future candles to form a signal. Historical calendar/news filtering and portfolio-wide
correlation limits are not yet replayed and are called out in the report.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yfinance as yf

from .config import SYMBOLS, TIMEFRAMES, MIN_REWARD_RISK, RISK_PER_TRADE_PCT
from .market_agent import MarketAgent
from .technical_agent import TechnicalAgent
from .structure_agent import StructureAgent
from .risk_agent import RiskAgent
from .decision_agent import ChiefAnalyst


def download(ticker: str, interval: str, period: str) -> pd.DataFrame:
    frame = yf.download(ticker, interval=interval, period=period,
                        auto_adjust=False, progress=False, threads=False)
    if frame is None or frame.empty:
        return pd.DataFrame()
    if isinstance(frame.columns, pd.MultiIndex):
        frame.columns = frame.columns.get_level_values(0)
    frame.columns = [str(c).lower() for c in frame.columns]
    frame = frame.dropna(subset=["open", "high", "low", "close"]).sort_index()
    idx = pd.DatetimeIndex(frame.index)
    frame.index = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    return frame[~frame.index.duplicated(keep="last")]


def pip_size(symbol: str) -> float:
    return 0.01 if symbol.endswith("JPY") else 0.0001


def replay_symbol(symbol: str, ticker: str, spread_pips: float, max_hold: int):
    h1 = download(ticker, "1h", TIMEFRAMES["H1"]["period"])
    d1 = download(ticker, "1d", TIMEFRAMES["D1"]["period"])
    if len(h1) < 120 or len(d1) < 80:
        return [], f"insufficient data (H1={len(h1)}, D1={len(d1)})"

    technical_agent, structure_agent = TechnicalAgent(), StructureAgent()
    market_agent, risk_agent, analyst = MarketAgent(), RiskAgent(), ChiefAnalyst()
    trades, i = [], 100
    pip = pip_size(symbol)
    while i < len(h1) - 2:
        as_of = h1.index[i] + pd.Timedelta(hours=1)
        h1_hist = h1.iloc[:i + 1].copy()
        d1_hist = d1.loc[d1.index < as_of].copy()
        h4_hist = market_agent.build_h4(h1_hist, now=as_of)
        frames = {"H1": h1_hist, "H4": h4_hist, "D1": d1_hist}
        technical, terr = technical_agent.analyze(frames, as_of=as_of)
        structure, serr = structure_agent.analyze(frames, as_of=as_of)
        if terr or serr or any(tf not in technical for tf in ("D1", "H4", "H1")):
            i += 1
            continue
        decision = analyst.decide(
            symbol, technical, {"ready": False}, {}, None, risk_agent,
            event_risk={"blocked": False}, structure=structure,
        )
        if decision.get("status") != "TECHNICAL_PREALERT":
            i += 1
            continue

        levels = decision["levels"]
        direction = decision["direction"]
        reference = float(levels["entry_reference"])
        sl, tp = float(levels["stop_loss"]), float(levels["take_profit"])
        risk_distance = abs(reference - sl)
        if risk_distance <= 0 or i + 1 >= len(h1):
            i += 1
            continue

        entry_bar = h1.iloc[i + 1]
        entry_mid = float(entry_bar["open"])
        entry = entry_mid + (spread_pips * pip / 2 if direction == "LONG" else -spread_pips * pip / 2)
        stop_hit = target_hit = False
        exit_price = None
        exit_time = None
        exit_index = None
        end = min(len(h1), i + 1 + max_hold)
        for j in range(i + 1, end):
            bar = h1.iloc[j]
            op, hi, lo = float(bar.open), float(bar.high), float(bar.low)
            if direction == "LONG":
                stop_hit, target_hit = lo <= sl, hi >= tp
                if stop_hit and target_hit:
                    exit_price = min(op, sl)
                    stop_hit, target_hit = True, False
                elif op <= sl:
                    exit_price, stop_hit = op, True
                elif op >= tp:
                    exit_price, target_hit = op, True
                elif stop_hit:
                    exit_price = sl
                elif target_hit:
                    exit_price = tp
            else:
                stop_hit, target_hit = hi >= sl, lo <= tp
                if stop_hit and target_hit:
                    exit_price = max(op, sl)
                    stop_hit, target_hit = True, False
                elif op >= sl:
                    exit_price, stop_hit = op, True
                elif op <= tp:
                    exit_price, target_hit = op, True
                elif stop_hit:
                    exit_price = sl
                elif target_hit:
                    exit_price = tp
            if exit_price is not None:
                exit_index, exit_time = j, h1.index[j]
                break

        if exit_price is None:
            exit_index = end - 1
            last = h1.iloc[exit_index]
            exit_price = float(last.close)
            exit_time = h1.index[exit_index]
            outcome = "TIME_EXIT"
        else:
            outcome = "SL" if stop_hit else "TP"

        exit_fill = exit_price - spread_pips * pip / 2 if direction == "LONG" else exit_price + spread_pips * pip / 2
        signed = (exit_fill - entry) if direction == "LONG" else (entry - exit_fill)
        net_r = signed / risk_distance
        trades.append({
            "symbol": symbol, "direction": direction, "setup_type": decision.get("setup_type"),
            "score": decision.get("quality_score"), "signal_time": as_of.isoformat(),
            "entry_time": h1.index[i + 1].isoformat(), "exit_time": exit_time.isoformat(),
            "entry": entry, "sl": sl, "tp": tp, "rr": levels.get("rr_target"),
            "outcome": outcome, "net_r": round(net_r, 4),
            "hold_bars": int(exit_index - i),
        })
        i = exit_index + 1
    return trades, None


def summarize(trades):
    if not trades:
        return {"trades": 0, "win_rate_pct": None, "net_r": 0.0, "profit_factor": None,
                "expectancy_r": None, "max_drawdown_r": 0.0}
    df = pd.DataFrame(trades).sort_values("exit_time")
    wins = df[df.net_r > 0]
    losses = df[df.net_r < 0]
    gross_win, gross_loss = float(wins.net_r.sum()), abs(float(losses.net_r.sum()))
    equity = df.net_r.cumsum()
    drawdown = equity - equity.cummax().clip(lower=0)
    return {
        "trades": int(len(df)),
        "wins": int((df.net_r > 0).sum()),
        "losses": int((df.net_r <= 0).sum()),
        "win_rate_pct": round(100 * len(wins) / len(df), 2),
        "net_r": round(float(df.net_r.sum()), 3),
        "profit_factor": round(gross_win / gross_loss, 3) if gross_loss else None,
        "expectancy_r": round(float(df.net_r.mean()), 4),
        "max_drawdown_r": round(float(drawdown.min()), 3),
        "avg_win_r": round(float(wins.net_r.mean()), 3) if len(wins) else None,
        "avg_loss_r": round(float(losses.net_r.mean()), 3) if len(losses) else None,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--spread-pips", type=float, default=1.5,
                        help="assumed round-trip spread in pips (Yahoo OHLC has no bid/ask)")
    parser.add_argument("--max-hold", type=int, default=168)
    parser.add_argument("--out", default="backtest_results")
    args = parser.parse_args()
    all_trades, errors = [], {}
    for symbol, ticker in SYMBOLS.items():
        try:
            trades, error = replay_symbol(symbol, ticker, args.spread_pips, args.max_hold)
            all_trades.extend(trades)
            if error:
                errors[symbol] = error
            print(f"{symbol}: {len(trades)} trades" + (f" — {error}" if error else ""), flush=True)
        except Exception as exc:
            errors[symbol] = f"{type(exc).__name__}: {exc}"
            print(f"{symbol}: ERROR {errors[symbol]}", flush=True)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(all_trades).to_csv(out / "trades.csv", index=False)
    summary = summarize(all_trades)
    summary.update({
        "strategy": "Forex Scanner v2 logic, v3 point-in-time replay harness",
        "data_source": "Yahoo Finance via yfinance",
        "h1_period": TIMEFRAMES["H1"]["period"],
        "d1_period": TIMEFRAMES["D1"]["period"],
        "assumed_round_trip_spread_pips": args.spread_pips,
        "max_hold_h1_bars": args.max_hold,
        "risk_per_trade_pct": RISK_PER_TRADE_PCT,
        "min_reward_risk": MIN_REWARD_RISK,
        "errors": errors,
        "limitations": [
            "Historical economic-calendar/news filter is not replayed; event_risk is disabled.",
            "Cross-pair correlation/exposure limits are not yet applied.",
            "Spread is a fixed estimate; historical bid/ask, commission and slippage are unavailable.",
            "H1 history is limited to the configured 60-day Yahoo window.",
            "This is an initial engineering backtest, not independent validation or a live-performance claim.",
        ],
        "generated_utc": datetime.now(timezone.utc).isoformat(),
    })
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
