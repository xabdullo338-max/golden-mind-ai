# 10 — Market Data Infrastructure & Real-Time Monitoring
## Sources
Binance Spot public WebSocket for live trades/book/ticker and REST candles/exchangeInfo for bootstrap/recovery. Authenticated account streams are isolated per broker account and reconnect with listen-key lifecycle where applicable. All provider calls pass through rate-limit and retry policy.

## Pipeline
Connect → validate schema/time → normalize symbol/precision → deduplicate sequence → update in-memory cache → persist selected candles/snapshots → publish tenant-safe events. Reconnect with exponential backoff and jitter; resubscribe; reconcile gaps with REST.

## Data quality
Track exchange timestamp, receive timestamp, sequence, source, age and validity. Reject crossed/invalid books, out-of-order data and stale ticks. Strategy must abstain when age exceeds policy. Record data gaps and feed health.

## Universe
Eligible active USDT Spot symbols only, with quote-volume, spread, volatility and exchange-filter screening. Exclude leveraged tokens and restricted/unsupported products. Universe refresh is bounded and cached.

## Monitoring
Per-connection status, message lag, reconnect count, REST weight, dropped messages, symbol coverage, candle gap and last good tick. User interface displays stale/connecting/degraded/healthy; never equate socket connected with valid market data.

## Tests
Recorded fixtures, malformed frames, duplicate/out-of-order updates, disconnect/reconnect, rate limit, clock drift and missing candle recovery.