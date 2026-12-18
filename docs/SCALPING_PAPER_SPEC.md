# Golden Mind AI — One-Second Scalping PAPER Specification

## User-selected operating profile
- Analyze the market once per second.
- Enter only when a multi-condition signal is confirmed.
- PAPER mode only; no real orders, no API trading keys, no withdrawals.
- Accepted operating ceiling: up to 100 trades per hour. This is a hard ceiling, never a quota and never a reason to force trades. The earlier 300-trades-per-minute figure is superseded and must not be used as a runtime target.

## Important distinction
A one-second analysis cadence does not mean one trade per second. A completed round trip requires an entry and an exit. The engine must remain idle when no valid setup exists. Actual Spot order throughput is subject to the account's current Binance order limits and request limits; query current exchange limits rather than hardcoding them.

## Data architecture
- Use Binance public market-data WebSocket streams, not REST polling every second.
- Subscribe to book-ticker data for the selected Spot symbols; retain best bid/ask and event timestamp.
- Reconnect safely, detect stale data, and stop generating entries while disconnected or stale.
- Sample/evaluate the latest market state on a one-second scheduler.
- Do not use forming one-minute candles as if they were completed candles.

## PAPER signal gates
An entry candidate must pass all configured checks:
1. Fresh bid/ask data and valid positive prices.
2. Spread below a configurable maximum.
3. Short-window momentum/price movement confirmation.
4. Trend/volatility filter; avoid illiquid or abnormally volatile conditions.
5. No existing position for the same symbol and no duplicate entry on the same signal.
6. Position sizing and available virtual cash checks.
7. Cooldown and per-minute PAPER event cap.

Signal thresholds must be configurable and tested against historical/replay data. A confidence score is a heuristic score, not a probability of profit.

## Risk controls for the first test
- Initial virtual balance: 300 USDT.
- Approved default symbols: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT and XRPUSDT.
- Maximum virtual position: 10 USDT until separately reviewed.
- Spot-only long positions; no shorting, margin, leverage, Futures, Martingale, or averaging down.
- Model fees, spread, and slippage on both entry and exit.
- Daily loss stop: 1.5% of daily starting equity; stop after four consecutive losing trades; total exposure capped at 50%; emergency stop blocks new entries.
- Preserve trade journal across app restarts.
- No live execution code is enabled by this specification.

## Metrics to display
- Market data age and WebSocket connection status.
- Analyses per minute, candidate signals, accepted/rejected signals and rejection reasons.
- PAPER entries/exits per minute (separate from analyses).
- Open positions, virtual balance, realized/unrealized PnL, fees, spread/slippage estimates.
- Win rate, profit factor, max drawdown and per-symbol results.

## Acceptance tests before wider PAPER testing
- Reconnect and stale-data tests.
- Duplicate-signal and duplicate-order prevention.
- Fee/spread/slippage accounting tests.
- Position sizing, loss-stop and emergency-stop tests.
- Replay tests across trending, sideways and volatile market periods.
- APK build and manual Android UI verification.

## Release gate
Remain PAPER-only until the strategy has passed automated tests and a sufficiently long, representative paper observation period. A high trade count is not a success criterion; risk-adjusted results and execution realism are.
