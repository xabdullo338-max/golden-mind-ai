# 08 — AI Trading Engine & Strategy Architecture
## Strategy framework
Strategies are deterministic, versioned modules that produce a candidate signal, not an order. Pipeline: universe filter → market-data validation → regime detection → feature calculation → strategy ensemble → confidence calibration → explainability → risk engine → execution coordinator.

## V1 strategies
- Trend-following: EMA structure, ADX/regime and volume confirmation.
- Momentum breakout: volatility-adjusted breakout with liquidity and spread filters.
- Mean-reversion: only in range regime; RSI/z-score with strict stop and no averaging down.
- Ensemble: weighted agreement with calibrated confidence; abstain on disagreement or low-quality data.

## Features
Use multi-timeframe candles, spread, quote volume, volatility/ATR, momentum, trend strength and market regime. Exclude illiquid, newly listed, halted or abnormal-spread markets. Avoid look-ahead bias; signals use closed candles unless a separately validated intrabar model exists.

## AI boundary
AI may summarize market context, rank candidates or explain signals. It cannot generate arbitrary executable orders, alter risk limits, decrypt credentials, disable kill switch or authorize LIVE. Deterministic code validates all outputs.

## Evaluation
Walk-forward validation, purged time-series splits, realistic fees, slippage, spread, latency and partial fills. Compare to buy/hold and cash baselines. Track expectancy, profit factor, drawdown, Sharpe/Sortino, turnover, exposure and tail loss. Avoid overfitting and survivorship bias. Paper forward-test before TESTNET.

## Decision
No minimum trade count or promise such as 100 trades/hour. If no valid setup exists, the correct action is no trade. Strategy versions and parameters are immutable once used for an order; changes create a new version.