from .config import MIN_REWARD_RISK, RISK_PER_TRADE_PCT


class RiskAgent:
    name = "Risk Manager"

    def provisional_levels(self, direction, price, atr, structure, risk_pct=None):
        """Build exits from confirmed swing structure; R:R is a hard acceptance filter."""
        if direction not in ("LONG", "SHORT") or not price or not atr or atr <= 0:
            return None
        if not isinstance(structure, dict):
            return None

        buffer = atr * 0.15
        max_stop_distance = atr * 4.0
        if direction == "LONG":
            supports = sorted(
                (float(level) for level in structure.get("swing_lows", [])
                 if 0 < float(level) < price),
                reverse=True,
            )
            resistances = sorted(
                float(level) for level in structure.get("swing_highs", [])
                if float(level) > price
            )
            valid_stops = [level - buffer for level in supports
                           if 0 < price - (level - buffer) <= max_stop_distance
                           and price - (level - buffer) >= atr * 0.5]
            if not valid_stops:
                return None
            entry, sl = price, valid_stops[0]
            risk_distance = entry - sl
            targets = [level for level in resistances
                       if (level - entry) / risk_distance >= MIN_REWARD_RISK]
            if not targets:
                return None
            tp = targets[0]
        else:
            resistances = sorted(
                (float(level) for level in structure.get("swing_highs", [])
                 if float(level) > price)
            )
            supports = sorted(
                (float(level) for level in structure.get("swing_lows", [])
                 if 0 < float(level) < price),
                reverse=True,
            )
            valid_stops = [level + buffer for level in resistances
                           if 0 < (level + buffer) - price <= max_stop_distance
                           and (level + buffer) - price >= atr * 0.5]
            if not valid_stops:
                return None
            entry, sl = price, valid_stops[0]
            risk_distance = sl - entry
            targets = [level for level in supports
                       if (entry - level) / risk_distance >= MIN_REWARD_RISK]
            if not targets:
                return None
            tp = targets[0]

        rr = abs(tp - entry) / abs(entry - sl)
        if rr + 1e-9 < MIN_REWARD_RISK:
            return None
        return {
            "entry_reference": entry,
            "stop_loss": sl,
            "take_profit": tp,
            "risk_pct_reference": RISK_PER_TRADE_PCT if risk_pct is None else risk_pct,
            "rr_target": round(rr, 2),
            "stop_basis": "confirmed swing structure + 0.15 ATR buffer",
            "target_basis": "nearest qualifying opposing swing level",
            "note": "Structure-based levels; verify broker quote, spread and execution costs.",
        }
