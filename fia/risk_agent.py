from .config import MIN_REWARD_RISK, RISK_PER_TRADE_PCT
from .execution_costs import BROKER_SPREAD_REFERENCE_PIPS, net_reward_risk, pip_size


class RiskAgent:
    name = "Risk Manager"

    def provisional_levels(self, direction, price, atr, structure, risk_pct=None, symbol=None):
        """Use H4 swings for protective stops and D1/H4 structure for technical targets."""
        if direction not in ("LONG", "SHORT") or not price or not atr or atr <= 0:
            return None
        if not isinstance(structure, dict):
            return None

        # Stops must be anchored to the nearer confirmed H4 swing, never an arbitrary H1 pivot.
        h4 = structure.get("H4", structure)
        d1 = structure.get("D1", {})
        if not isinstance(h4, dict):
            return None
        spread_pips = BROKER_SPREAD_REFERENCE_PIPS.get(symbol) if symbol else None
        spread_buffer = (spread_pips * pip_size(symbol) * 1.5) if spread_pips is not None else 0.0
        buffer = max(atr * 0.15, spread_buffer)
        max_stop_distance = atr * 4.0

        d1_lows = d1.get("swing_lows", []) if isinstance(d1, dict) else []
        d1_highs = d1.get("swing_highs", []) if isinstance(d1, dict) else []
        h4_lows, h4_highs = h4.get("swing_lows", []), h4.get("swing_highs", [])
        # Targets may use D1/H4, but exclude H1 micro-levels to reduce fragile TP placement.
        target_lows = list(d1_lows) + list(h4_lows)
        target_highs = list(d1_highs) + list(h4_highs)

        if direction == "LONG":
            supports = sorted((float(x) for x in h4_lows if 0 < float(x) < price), reverse=True)
            valid_stops = [x - buffer for x in supports
                           if 0 < price - (x - buffer) <= max_stop_distance
                           and price - (x - buffer) >= atr * 0.5]
            if not valid_stops:
                return None
            entry, sl = price, valid_stops[0]
            risk_distance = entry - sl
            # The nearest opposing structure is the first obstacle. Never skip it
            # merely to manufacture a larger R:R at a more distant swing.
            targets = sorted(set(float(x) for x in target_highs if float(x) > entry))
            if not targets:
                return None
            tp = targets[0]
            if (tp - entry) / risk_distance < MIN_REWARD_RISK:
                return None
        else:
            resistances = sorted(float(x) for x in h4_highs if float(x) > price)
            valid_stops = [x + buffer for x in resistances
                           if 0 < (x + buffer) - price <= max_stop_distance
                           and (x + buffer) - price >= atr * 0.5]
            if not valid_stops:
                return None
            entry, sl = price, valid_stops[0]
            risk_distance = sl - entry
            # The nearest opposing structure is the first obstacle. Never skip it
            # merely to manufacture a larger R:R at a more distant swing.
            targets = sorted(set(float(x) for x in target_lows if 0 < float(x) < entry), reverse=True)
            if not targets:
                return None
            tp = targets[0]
            if (entry - tp) / risk_distance < MIN_REWARD_RISK:
                return None

        gross_rr = abs(tp - entry) / abs(entry - sl)
        estimated_net_rr = (net_reward_risk(entry, sl, tp, symbol)
                            if symbol in BROKER_SPREAD_REFERENCE_PIPS else gross_rr)
        if estimated_net_rr is None or estimated_net_rr + 1e-9 < MIN_REWARD_RISK:
            return None

        # Invalidate a market entry that has moved materially from the signal reference.
        max_deviation = min(abs(entry - sl) * 0.10, atr * 0.25)
        return {
            "entry_reference": entry,
            "stop_loss": sl,
            "take_profit": tp,
            "risk_pct_reference": RISK_PER_TRADE_PCT if risk_pct is None else risk_pct,
            "rr_target": round(gross_rr, 2),
            "net_rr_estimate": round(estimated_net_rr, 2),
            "max_entry_deviation": max_deviation,
            "stop_basis": "confirmed H4 swing + max(0.15 ATR, 1.5 × reference spread)",
            "target_basis": "nearest opposing D1/H4 structure level; reject if it blocks minimum R:R",
            "note": "Net R:R is an estimate; live Bid/Ask and execution must be checked in MT5.",
        }
