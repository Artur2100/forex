"""Execution-cost reference estimates for Alfa-Forex MT5 FX signals.

IMPORTANT: GitHub Actions has no live MT5 terminal connection. Values below are
published broker spread references, not executable/live quotes. Always check
the live Bid/Ask in MT5 before a market order.
"""
from dataclasses import dataclass

# Published Alfa-Forex contract specification reference, 28 Sep 2026.
# FX contract size: 1,000 units of the base currency per 1.00 lot.
# Spread values are shown by the broker in pips.
BROKER_SPREAD_REFERENCE_PIPS = {
    "EUR/USD": 1.4,
    "GBP/USD": 2.1,
    "USD/JPY": 2.0,
    "AUD/USD": 2.3,
    "USD/CAD": 2.1,
    "USD/CHF": 2.0,
    "NZD/USD": 2.5,
    "EUR/GBP": 2.0,
    "EUR/JPY": 2.2,
    "GBP/JPY": 4.6,
    "AUD/JPY": 2.4,
    "GBP/CHF": 4.0,
    "EUR/AUD": 4.0,
    "GBP/AUD": 5.4,
    "AUD/NZD": 5.4,
}
FX_CONTRACT_SIZE = 1000
REFERENCE_VOLUME_LOTS = 0.01


def pip_size(symbol):
    """Standard FX pip size; JPY-quoted pairs use 0.01, others 0.0001."""
    return 0.01 if symbol.endswith("/JPY") else 0.0001


def execution_reference(symbol, entry, stop_loss, direction, volume=REFERENCE_VOLUME_LOTS):
    """Return indicative spread/stop metrics in quote currency, not account currency."""
    spread_pips = BROKER_SPREAD_REFERENCE_PIPS.get(symbol)
    if spread_pips is None or entry is None or stop_loss is None:
        return None
    stop_distance = abs(float(entry) - float(stop_loss))
    if stop_distance <= 0:
        return None
    pip = pip_size(symbol)
    spread_price = spread_pips * pip
    spread_cost_quote = spread_price * FX_CONTRACT_SIZE * volume
    stop_movement_quote = stop_distance * FX_CONTRACT_SIZE * volume
    return {
        "spread_reference_pips": spread_pips,
        "spread_reference_price": spread_price,
        "spread_to_sl_pct": spread_price / stop_distance * 100.0,
        "spread_width_cost_quote": spread_cost_quote,
        "entry_to_sl_movement_quote": stop_movement_quote,
        "quote_currency": symbol.split("/")[1],
        "volume_lots_reference": volume,
        "stop_trigger_side": "Bid" if direction == "LONG" else "Ask",
        "spread_source_date": "2026-09-28",
    }
