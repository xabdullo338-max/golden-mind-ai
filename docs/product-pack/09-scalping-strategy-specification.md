# Golden Mind AI — Scalping Strategy Specification

Version 1.0 · 28 December 2026

# 09 — Scalping Strategy Specification
Analyze continuously from WebSocket feeds; never force an entry to meet a trade quota. Initial mode is Spot long-only. Entry needs fresh bid/ask, spread/liquidity thresholds, short momentum, order-flow confirmation, trend context, acceptable volatility, symbol cooldown and no duplicate position.

Expected move must exceed fees, spread and slippage with a safety margin. Exit paths: hard stop, take-profit, trailing exit, time stop and thesis invalidation. Portfolio controls: max positions, per-symbol cap, correlated exposure, aggregate exposure and protected reserve. Evaluate net expectancy, drawdown, fee drag, slippage and market-regime stability, not win rate alone.
