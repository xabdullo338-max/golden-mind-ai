# Golden Mind AI — AI Trading Engine Architecture

Version 1.0 · 28 December 2026

# 07 — AI Trading Engine Architecture
Pipeline: feed validation → features → regime detection → candidate strategies → explainable scoring → deterministic Risk Guard → execution proposal → order router.

Feature families: trend, momentum, volatility, relative volume, spread/liquidity, order-book imbalance, trade-flow delta and multi-timeframe context. Each feature carries source, timestamp, timeframe and quality.

AI may recommend BUY_CANDIDATE, HOLD, REDUCE or CLOSE with rationale and invalidation. It cannot place orders directly, raise allocation, disable stops or enable LIVE. Risk engine may reject any recommendation. A confidence score is a heuristic, not probability of profit.
