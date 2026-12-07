# Forex Scanner v3 — Technical + News + Macro Confluence

## Decision model
The nine-agent pipeline separates market data, technical indicators, market structure, official news, macro currency bias, economic calendar, correlation, structural risk and final decision. News and macro are directional inputs when there is explicit, recent, currency-mapped official central-bank policy language. Generic headlines and economic release names are not assigned a bullish/bearish direction without a verified result.

## Directional confluence
- Technical structure establishes the candidate direction: D1/H4 alignment with H1 BOS and retest, or confirmed H4 CHoCH with H1 retest and liquidity sweep.
- Macro agent builds per-currency hawkish/dovish scores from explicit official-source language, time-decayed over 72 hours.
- Pair bias compares base and quote currencies. If a clear macro direction opposes the technical setup, the setup is rejected as DIRECTIONAL_CONFLICT. If macro is neutral, technical setup may proceed; if aligned, the score receives a confluence bonus.
- Recent HIGH-impact mapped headlines and scheduled calendar windows remain separate risk blocks.
- Macro bias is a heuristic context signal, not a forecast or guarantee.

## Quality score
The 0–100 score is a heuristic display only, not win probability and not a rejection threshold. Mandatory data validity, confirmed structure, momentum, calendar, macro conflict and actual structural R:R checks remain independent gates.

## Risk and validation
Risk reference is 1% per trade. Minimum actual structural R:R is 1:2. SL uses confirmed swing structure plus 0.15 ATR buffer; TP uses the nearest opposing swing that meets minimum R:R. Broker spread, commission, swap and slippage must be checked before manual execution.

Before live use, run chronological backtests with realistic transaction costs, out-of-sample and walk-forward validation, then paper/forward-test. Report win rate alongside expectancy in R, profit factor, maximum drawdown, sample size, MAE/MFE and confidence intervals. No filter set guarantees a higher win rate.
