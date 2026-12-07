"""Alfa-Forex execution-cost estimates and RUB risk sizing.

The scanner runs in GitHub Actions and has no live MT5 quote feed.
Published spreads and Yahoo FX conversion rates are indicative only.
The user must verify live Bid/Ask in MT5 before a market order.
"""
from functools import lru_cache
import math

BROKER_SPREAD_REFERENCE_PIPS = {
    "EUR/USD": 1.4, "GBP/USD": 2.1, "USD/JPY": 2.0, "AUD/USD": 2.3,
    "USD/CAD": 2.1, "USD/CHF": 2.0, "NZD/USD": 2.5, "EUR/GBP": 2.0,
    "EUR/JPY": 2.2, "GBP/JPY": 4.6, "AUD/JPY": 2.4, "GBP/CHF": 4.0,
    "EUR/AUD": 4.0, "GBP/AUD": 5.4, "AUD/NZD": 5.4,
}
FX_CONTRACT_SIZE = 1000
REFERENCE_VOLUME_LOTS = 0.01
DEFAULT_SLIPPAGE_PIPS = 0.5


def pip_size(symbol):
    return 0.01 if symbol.endswith("/JPY") else 0.0001


def execution_reference(symbol, entry, stop_loss, direction, volume=REFERENCE_VOLUME_LOTS):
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
        "entry_side": "Ask" if direction == "LONG" else "Bid",
        "spread_source_date": "2026-09-28",
    }


@lru_cache(maxsize=16)
def quote_to_rub_rate(currency):
    """Indicative latest daily conversion rate from quote currency into RUB."""
    currency = str(currency).upper()
    if currency == "RUB":
        return 1.0
    try:
        import yfinance as yf
        direct = yf.Ticker(f"{currency}RUB=X").history(period="5d", interval="1d")
        if direct is not None and not direct.empty:
            value = float(direct["Close"].dropna().iloc[-1])
            if math.isfinite(value) and value > 0:
                return value
        inverse = yf.Ticker(f"RUB{currency}=X").history(period="5d", interval="1d")
        if inverse is not None and not inverse.empty:
            value = float(inverse["Close"].dropna().iloc[-1])
            if math.isfinite(value) and value > 0:
                return 1.0 / value
    except Exception:
        return None
    return None


def calculate_rub_risk(symbol, entry, stop_loss, direction, balance_rub,
                        risk_pct=1.0, spread_pips=None,
                        slippage_pips=DEFAULT_SLIPPAGE_PIPS,
                        conversion_rate=None):
    """Estimate all-in loss and conservative lot size in account RUB.

    Uses 1,000 base-currency units per 1.00 lot per Alfa-Forex spec.
    Lot step is rounded DOWN to 0.01. No lot is returned if conversion is missing.
    """
    if direction not in ("LONG", "SHORT") or not entry or not stop_loss:
        return None
    distance = abs(float(entry) - float(stop_loss))
    if distance <= 0 or float(balance_rub) <= 0 or float(risk_pct) <= 0:
        return None
    quote = symbol.split("/")[1]
    rate = conversion_rate if conversion_rate is not None else quote_to_rub_rate(quote)
    if rate is None or not math.isfinite(float(rate)) or float(rate) <= 0:
        return {
            "status": "CONVERSION_UNAVAILABLE", "quote_currency": quote,
            "reason": f"Нет надёжного курса {quote}/RUB; лот и риск в рублях не рассчитаны",
        }
    spread = BROKER_SPREAD_REFERENCE_PIPS.get(symbol) if spread_pips is None else float(spread_pips)
    if spread is None or spread < 0:
        return {"status": "SPREAD_UNAVAILABLE", "quote_currency": quote,
                "reason": "Нет оценки спреда; размер позиции не рассчитан"}
    pip = pip_size(symbol)
    spread_price = spread * pip
    slippage_price = max(0.0, float(slippage_pips)) * pip
    # Stop movement + one spread + conservative stop slippage, per 1.00 lot.
    stop_quote = distance * FX_CONTRACT_SIZE
    spread_quote = spread_price * FX_CONTRACT_SIZE
    slippage_quote = slippage_price * FX_CONTRACT_SIZE
    per_lot_rub = (stop_quote + spread_quote + slippage_quote) * float(rate)
    budget = float(balance_rub) * float(risk_pct) / 100.0
    raw_lots = budget / per_lot_rub if per_lot_rub > 0 else 0.0
    lots = math.floor((raw_lots + 1e-12) * 100) / 100
    estimated_risk = lots * per_lot_rub
    return {
        "status": "OK" if lots >= 0.01 else "BELOW_MIN_LOT",
        "balance_rub": round(float(balance_rub), 2),
        "risk_budget_rub": round(budget, 2),
        "risk_pct": float(risk_pct),
        "quote_currency": quote,
        "quote_to_rub": float(rate),
        "spread_pips_reference": float(spread),
        "slippage_pips_buffer": float(slippage_pips),
        "stop_loss_per_lot_rub": round(stop_quote * float(rate), 2),
        "spread_per_lot_rub": round(spread_quote * float(rate), 2),
        "slippage_buffer_per_lot_rub": round(slippage_quote * float(rate), 2),
        "all_in_loss_per_lot_rub": round(per_lot_rub, 2),
        "recommended_lots": lots if lots >= 0.01 else None,
        "estimated_risk_rub": round(estimated_risk, 2) if lots >= 0.01 else None,
        "raw_lots_before_rounding": round(raw_lots, 4),
        "note": "Оценка: справочный спред + буфер проскальзывания; не гарантия фактического убытка.",
    }


def net_reward_risk(entry, stop_loss, take_profit, symbol,
                    spread_pips=None, slippage_pips=DEFAULT_SLIPPAGE_PIPS):
    """Conservative estimated net R:R after spread and slippage on both sides."""
    spread = BROKER_SPREAD_REFERENCE_PIPS.get(symbol) if spread_pips is None else float(spread_pips)
    if spread is None:
        return None
    friction = (float(spread) + 2.0 * max(0.0, float(slippage_pips))) * pip_size(symbol)
    risk = abs(float(entry) - float(stop_loss)) + friction
    reward = abs(float(take_profit) - float(entry)) - friction
    return max(0.0, reward) / risk if risk > 0 else None
