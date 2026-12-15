# 12 — Portfolio, Balance & Performance Analytics
## Ledger model
Store broker balance snapshots, fills, fees, deposits/withdrawals metadata where available, realized PnL ledger and open-position marks. V1 does not provide withdrawal actions. Separate realized and unrealized PnL; do not infer deposits as profit.

## Calculations
Use Decimal/NUMERIC for quantities and money. Realized PnL is fill-based net of fees; unrealized PnL uses a timestamped mark price. Equity = available + locked assets valued under explicit conversion policy. Missing conversion price yields incomplete valuation, not zero.

## Views
Overview cards: equity, cash, realized PnL, unrealized PnL, daily change, open positions. Charts: equity curve, drawdown, PnL by symbol, trade distribution, fees and exposure. Orders/trades table supports filters and export under tenant scope.

## Data quality
Every metric includes as-of timestamp, source and confirmed/stale state. Distinguish demo values from actual broker data. Never fabricate sample PnL in production UI.

## Performance metrics
Win rate is not sufficient. Include expectancy, profit factor, average win/loss, max drawdown, exposure, turnover, fees and sample size. Clearly label period and methodology.