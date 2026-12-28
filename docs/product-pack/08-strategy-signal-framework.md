# Golden Mind AI — Strategy & Signal Framework

Version 1.0 · 28 December 2026

# 08 — Strategy & Signal Framework
Signal schema: ID, tenant/account/session, symbol, environment, strategy/version, side, timestamp, data age, timeframe, score, features, rationale, invalidation, expiry and risk decision.

Candidate scoring penalizes stale data, wide spread, low liquidity, abnormal volatility and conflicting timeframes. Strategy versions have parameters, compatible symbols, allowed environments, max allocation and validation status.

No-trade states: stale feed, high spread, low liquidity, exchange maintenance, abnormal volatility, daily-loss lock, unreconciled account or open circuit breaker. Promotion requires backtest, replay, forward PAPER and TESTNET review.
