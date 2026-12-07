import pandas as pd

class CorrelationAgent:
    name = "Correlation Agent"
    MIN_OBSERVATIONS = 40
    LOOKBACK_BARS = 120
    BLOCK_THRESHOLD = 0.85

    def analyze(self, symbol_results, decisions=None):
        """Measure synchronized H1 close-to-close return correlation and filter duplicate exposure."""
        frames = {}
        for symbol, result in symbol_results.items():
            raw = result.get("frames", result) if isinstance(result, dict) else None
            frame = raw.get("H1") if isinstance(raw, dict) else None
            if frame is None or getattr(frame, "empty", True) or "close" not in frame:
                continue
            close = pd.to_numeric(frame["close"], errors="coerce").tail(self.LOOKBACK_BARS + 1)
            returns = close.pct_change().replace([float("inf"), float("-inf")], pd.NA).dropna()
            if len(returns) >= self.MIN_OBSERVATIONS:
                frames[symbol] = returns.rename(symbol)
        if len(frames) < 2:
            return {"status": "INSUFFICIENT_DATA", "correlations": {}, "filtered": [],
                    "note": "Недостаточно синхронных H1 данных для надёжной оценки корреляции."}

        matrix = pd.concat(frames.values(), axis=1, join="inner").dropna()
        if len(matrix) < self.MIN_OBSERVATIONS:
            return {"status": "INSUFFICIENT_OVERLAP", "correlations": {}, "filtered": [],
                    "observations": len(matrix)}
        corr = matrix.corr()
        pairs = {}
        for i, left in enumerate(corr.columns):
            for right in corr.columns[i + 1:]:
                pairs[f"{left}|{right}"] = round(float(corr.loc[left, right]), 3)

        candidates = [d for d in (decisions or [])
                      if d.get("status") in ("TECHNICAL_PREALERT", "FINAL_SIGNAL")]
        # Keep the strongest setup in each highly correlated, same-direction exposure cluster.
        candidates.sort(key=lambda d: (d.get("quality_score", 0), d.get("symbol", "")), reverse=True)
        kept, filtered = [], []
        for candidate in candidates:
            conflict = None
            for accepted in kept:
                key = f"{candidate['symbol']}|{accepted['symbol']}"
                reverse_key = f"{accepted['symbol']}|{candidate['symbol']}"
                value = pairs.get(key, pairs.get(reverse_key))
                if value is None:
                    continue
                same_exposure = (
                    candidate.get("direction") == accepted.get("direction")
                    and value >= self.BLOCK_THRESHOLD
                ) or (
                    candidate.get("direction") != accepted.get("direction")
                    and value <= -self.BLOCK_THRESHOLD
                )
                if same_exposure:
                    conflict = (accepted["symbol"], value)
                    break
            if conflict:
                candidate["status"] = "CORRELATION_BLOCK"
                candidate["reason"] = (f"Same-direction exposure overlaps {conflict[0]} "
                                       f"(H1 correlation {conflict[1]:.2f} >= {self.BLOCK_THRESHOLD:.2f})")
                filtered.append(candidate["symbol"])
            else:
                kept.append(candidate)
        return {"status": "OK", "correlations": pairs, "filtered": filtered,
                "observations": len(matrix), "threshold": self.BLOCK_THRESHOLD}
