# 22. AI Intelligence & Advanced Analytics

## Product intent

Golden Mind AI uses market data, deterministic strategy rules and risk controls to identify candidate Spot opportunities. Intelligence output is advisory to the guarded execution engine; it must never override risk, reconciliation, market freshness or account authorization.

## Current intelligence pipeline

1. Discover active Binance Spot USDT symbols from public exchange metadata.
2. Rank the eligible universe by quote volume, subject to configured symbol limits.
3. Retrieve completed 1-hour candles.
4. Calculate trend context (SMA20/SMA50), 24-hour return, realized volatility, relative volume and high/low context.
5. Return a conservative label: WATCH_BUY, WATCH_SELL, WAIT or BLOCK.
6. Expose reasoning and market context through the authenticated read-only /market-intelligence endpoint.

Public market data is read-only and must not receive private API-key headers.

## Strategy and analytics principles

- Never generate a trade solely to meet a target number of trades per hour.
- Use completed candles for indicator decisions; do not treat a forming candle as final.
- Reject stale or incomplete market data.
- Apply spread, slippage, fee, position-size, exposure and daily-loss checks before order submission.
- Maintain a clear reason for every accepted, rejected or exited signal.
- Separate historical backtest results from forward performance. Backtests do not guarantee future results.
- Do not call a deterministic indicator engine a predictive AI model unless it has been trained, evaluated and monitored as one.

## Advanced analytics roadmap

- Per-symbol and per-regime performance attribution.
- Walk-forward validation and out-of-sample testing.
- Fee/slippage sensitivity and latency analysis.
- Portfolio correlation and concentration monitoring.
- Market-regime classification with explicit confidence and calibration.
- Drift detection and model/version rollback.
- News/macro feeds only after provider licensing, reliability and provenance checks.
- Human-readable explanations and reproducible signal snapshots.

## Model governance

Every model or strategy release must include:
- version identifier and source commit;
- training/evaluation dataset provenance where applicable;
- train/validation/test time windows without leakage;
- baseline comparison and confidence/calibration metrics;
- drawdown, tail-risk and turnover measurements;
- known failure modes and disable switch;
- shadow/PAPER period before TESTNET execution.

No model may modify risk ceilings, enable LIVE, change broker permissions or bypass kill switches.

## Current implementation status

Implemented: deterministic adaptive ensemble strategy, indicator calculations, read-only Global Market Intelligence, backtesting with fees/slippage and conservative stop-first behavior, trade-rate limits and risk gates.

Not implemented: verified external news/macro provider, production ML training pipeline, walk-forward governance dashboard, model registry, drift monitoring and statistically validated profitability claims.
