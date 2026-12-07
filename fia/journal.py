import csv
import pandas as pd
from datetime import datetime, timedelta, timezone
from pathlib import Path

JOURNAL_PATH = Path("journal.csv")
FIELDS = [
    "id", "created_utc", "symbol", "direction", "strategy", "source", "entry", "sl", "tp", "rr_target",
    "status", "outcome_r", "resolved_utc", "bars_to_resolution",
    "inverse_status", "inverse_outcome_r", "notes"
]

def _dt(value):
    stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)

def load_journal():
    if not JOURNAL_PATH.exists():
        return []
    with JOURNAL_PATH.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

def save_journal(rows):
    with JOURNAL_PATH.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

def add_alert(rows, decision, source="Yahoo Finance"):
    h1, levels = decision["h1"], decision["levels"]
    key = f"{decision['symbol']}|{decision['direction']}|{h1['bar_time']}"
    if any(row["id"] == key for row in rows):
        return False
    rows.append({
        "id": key,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "symbol": decision["symbol"],
        "direction": decision["direction"],
        "strategy": decision.get("setup_type", "LEGACY"),
        "source": source,
        "entry": f"{levels['entry_reference']:.10g}",
        "sl": f"{levels['stop_loss']:.10g}",
        "tp": f"{levels['take_profit']:.10g}",
        "rr_target": f"{levels['rr_target']:.2f}",
        "status": "OPEN",
        "outcome_r": "",
        "resolved_utc": "",
        "bars_to_resolution": "",
        "inverse_status": "OPEN",
        "inverse_outcome_r": "",
        "notes": "Hypothetical alert; assumes entry at completed H1 close; not a real executed trade."
    })
    return True

def _resolve_path(bars, entry, sl, tp, direction):
    """Resolve a hypothetical path using completed OHLC bars; ambiguous bars are not guessed."""
    for count, (stamp, candle) in enumerate(bars.iterrows(), start=1):
        high, low = float(candle["high"]), float(candle["low"])
        if direction == "LONG":
            sl_hit, tp_hit = low <= sl, high >= tp
        else:
            sl_hit, tp_hit = high >= sl, low <= tp
        if sl_hit and tp_hit:
            return "AMBIGUOUS_SAME_CANDLE", "", stamp.to_pydatetime().isoformat(), str(count)
        if tp_hit:
            rr = abs(tp - entry) / abs(entry - sl)
            return "TP_HIT", f"{rr:.2f}", stamp.to_pydatetime().isoformat(), str(count)
        if sl_hit:
            return "SL_HIT", "-1.0", stamp.to_pydatetime().isoformat(), str(count)
    return "OPEN", "", "", ""


def can_alert(rows, symbol, now=None, cooldown_hours=4):
    """Avoid stacking hypothetical entries on one pair and revenge re-entry after a stop."""
    now = now or datetime.now(timezone.utc)
    for row in rows:
        if row.get("symbol") != symbol:
            continue
        if row.get("status") == "OPEN":
            return False
        if row.get("status") == "SL_HIT" and row.get("resolved_utc"):
            try:
                if now - _dt(row["resolved_utc"]) < timedelta(hours=cooldown_hours):
                    return False
            except (TypeError, ValueError):
                continue
    return True


def update_outcomes(rows, frames_by_symbol, max_days=7):
    now = datetime.now(timezone.utc)
    for row in rows:
        if row.get("status") != "OPEN" and row.get("inverse_status", "") != "OPEN":
            continue
        frame = frames_by_symbol.get(row["symbol"], {}).get("H1")
        if frame is None or frame.empty:
            continue
        entry_time = _dt(row["id"].rsplit("|", 1)[-1])
        entry = float(row["entry"])
        sl, tp = float(row["sl"]), float(row["tp"])
        direction = row["direction"]
        bars = frame.copy()
        if bars.index.tz is None:
            bars.index = bars.index.tz_localize("UTC")
        else:
            bars.index = bars.index.tz_convert("UTC")
        # Only completed H1 candles may resolve either path.
        bars = bars[bars.index > entry_time]
        bars = bars[bars.index <= pd.Timestamp(now).floor("h") - pd.Timedelta(hours=1)]

        if row.get("status") == "OPEN":
            status, outcome, resolved, count = _resolve_path(bars, entry, sl, tp, direction)
            if status != "OPEN":
                row["status"], row["outcome_r"] = status, outcome
                row["resolved_utc"], row["bars_to_resolution"] = resolved, count

        # Counterfactual reverse-direction track: reflect SL/TP around the same entry.
        # This is an analytical shadow test, never a live trading instruction.
        if row.get("inverse_status", "OPEN") == "OPEN":
            inverse_direction = "SHORT" if direction == "LONG" else "LONG"
            inverse_sl, inverse_tp = 2 * entry - sl, 2 * entry - tp
            status, outcome, resolved, count = _resolve_path(
                bars, entry, inverse_sl, inverse_tp, inverse_direction
            )
            if status != "OPEN":
                row["inverse_status"], row["inverse_outcome_r"] = status, outcome

        if now - entry_time > timedelta(days=max_days):
            if row.get("status") == "OPEN":
                row["status"] = "EXPIRED_7D"
                row["resolved_utc"] = now.isoformat()
                row["notes"] += " No TP/SL touch detected in available data within 7 days."
            if row.get("inverse_status", "") == "OPEN":
                row["inverse_status"] = "EXPIRED_7D"
    return rows


def summary(rows, strategy=None):
    selected = [r for r in rows if strategy is None or r.get("strategy", "LEGACY") == strategy]
    closed = [r for r in selected if r["status"] in ("TP_HIT", "SL_HIT")]
    wins = sum(r["status"] == "TP_HIT" for r in closed)
    losses = sum(r["status"] == "SL_HIT" for r in closed)
    decided = wins + losses
    total_r = sum(float(r["outcome_r"]) for r in closed)
    inverse_closed = [r for r in selected if r.get("inverse_status") in ("TP_HIT", "SL_HIT")]
    inverse_wins = sum(r.get("inverse_status") == "TP_HIT" for r in inverse_closed)
    inverse_losses = sum(r.get("inverse_status") == "SL_HIT" for r in inverse_closed)
    inverse_r = sum(float(r.get("inverse_outcome_r") or 0) for r in inverse_closed)
    return {
        "inverse_wins": inverse_wins,
        "inverse_losses": inverse_losses,
        "inverse_closed": len(inverse_closed),
        "inverse_win_rate_pct": (inverse_wins / len(inverse_closed) * 100) if inverse_closed else None,
        "inverse_net_r": inverse_r,
        "total_alerts": len(selected),
        "open": sum(r["status"] == "OPEN" for r in selected),
        "wins": wins,
        "losses": losses,
        "ambiguous": sum(r["status"] == "AMBIGUOUS_SAME_CANDLE" for r in selected),
        "expired": sum(r["status"] == "EXPIRED_7D" for r in selected),
        "win_rate_pct": (wins / decided * 100) if decided else None,
        "net_r": total_r,
        "closed": decided
    }
