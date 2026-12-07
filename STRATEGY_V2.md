# Forex Scanner v2.0 — Trend Following + Confirmed Reversal

## Trend Following
A setup requires aligned D1/H4 confirmed structure, a recent H1 break in the same direction, a completed H1 retest candle, H4/H1 EMA slope support, H1 momentum confirmation, valid structural exits and actual R:R >= 1:2.5.

## Confirmed Reversal
A setup requires a recent H4 CHoCH against the previous confirmed structure, an H1 break in the new direction followed by a retest, and a liquidity sweep on H1 or H4. EMA/RSI/ADX cannot replace these structural conditions.

## Structure detection
- Swing pivots require three completed candles on each side.
- BOS/CHoCH uses a completed candle close across a confirmed swing level.
- Retest requires a later completed candle to touch the level within 0.35 ATR and close back on the breakout side.
- Liquidity sweep requires a wick beyond a confirmed swing by at least 0.05 ATR and a close back across the level.
- Incomplete H1/H4/D1 candles are excluded.

## Quality score
The 0–100 score is a heuristic checklist, not a probability of winning. Setups below 75 are rejected. Mandatory data, structure, momentum, calendar and R:R gates cannot be overridden by a high score.

## Risk and validation
Swing risk reference remains 1%. Minimum actual structural R:R is 1:2.5; 1:3 is preferred, not forced. TP must be a real opposing swing level. Broker spread, commission, swap and slippage must be checked before manual execution.

Before live use, run chronological backtests with realistic transaction costs, out-of-sample and walk-forward validation, then paper/forward-test. Report win rate alongside expectancy in R, profit factor, maximum drawdown, sample size, MAE/MFE and confidence intervals. No filter set guarantees a higher win rate.
