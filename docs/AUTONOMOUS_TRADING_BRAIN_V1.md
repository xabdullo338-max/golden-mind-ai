# Golden Mind AI — Autonomous Trading Brain v1.0

## Product direction

Replace the legacy PAPER-first navigation with a single, polished Spot trading workspace. Keep simulation/backtesting as an internal validation capability, not as a user-facing legacy tab. The app is a control surface; a dedicated always-on worker owns execution when deployed. A phone-only process cannot trade while the phone is powered off.

## User experience

- Welcome/login: username + five-digit PIN, numeric keypad, show/hide PIN, clear inline errors, connection test, loading state, accessible focus/keyboard behavior.
- Security: never store PIN in plaintext; use a salted password hash server-side, persistent rate limiting and escalating lockouts, short-lived access tokens, device/session revocation, optional Android biometric unlock after first authenticated enrollment. Five-digit PIN alone is not sufficient account security without these controls.
- Remove the confusing green text-only local-mode entry. No hidden tap targets; every action is a real, labelled button with feedback.
- Main navigation: Overview, Markets, Positions, AI Brain, Risk & Security, Settings. Remove duplicate legacy PAPER/Scalp tabs.
- Visual design: dark navy base, restrained electric-blue and warm-gold accents, clear typography, comfortable spacing, consistent cards, accessible contrast, responsive layouts and empty/loading/error states.

## Autonomous Brain

Separate specialist services with explicit contracts:
1. Market Intelligence — eligible Spot universe, liquidity, spread, volatility, trend and market regime.
2. Signal Engine — multi-timeframe EMA 9/21/50, RSI 14, MACD, Bollinger Bands, ATR, VWAP, volume/relative volume, order-book imbalance, spread and momentum. Signals must include timestamp, source freshness, confidence and reasons.
3. Position Manager — monitor each open position; protect downside, move trailing protection only according to deterministic rules, allow partial exits, and close when the thesis is invalidated. Never promise maximum profit or minimum loss.
4. Portfolio/Risk Guard — independent hard veto over every entry and exit; enforce per-trade risk, daily loss, exposure, max open positions, symbol concentration, cooldown after loss streaks and stale-data blocks.
5. Execution/Reconciliation — idempotent client order IDs, exchange acknowledgement, fill tracking, partial-fill handling, cancel/replace safety, reconnect reconciliation and emergency stop.
6. Decision Journal — record every signal, veto, order, fill, position action, model/rule version and human authorization.

The AI may choose BUY/HOLD/REDUCE/CLOSE only inside deterministic risk limits. It cannot override the risk guard, invent prices, trade stale feeds, increase position size after losses, or enable withdrawals.

## Scalping policy

- Scan a dynamically selected, liquid Binance Spot USDT universe (initial cap 30 symbols).
- Evaluate fast market data, but use closed candles for slower indicators and freshness checks for order-book data.
- Support 1m/5m/15m context, plus spread, volatility, volume and order-book imbalance filters.
- Parallel multi-position scalping is required: multiple independent Spot positions may be opened in the same second when separate symbols produce valid signals and all portfolio/risk checks pass. Positions may close independently at different times.
- There is no target of 10–15 trades per hour. Concurrency is controlled by configurable maximum simultaneous positions, total portfolio exposure, per-symbol exposure, available balance, exchange rate limits and risk budget. The initial cap should be configurable (for example, 10 simultaneous positions during validation), not unlimited.
- The engine must evaluate each candidate atomically against the latest portfolio state so simultaneous signals cannot overspend available balance or exceed exposure limits. Reserve capital/risk before submitting each order; handle partial fills, rejected orders and duplicate signals idempotently.
- Every candidate must estimate fees, spread, slippage and expected adverse movement before order submission. No-trade is the correct decision when post-cost edge is inadequate.
- Enforce per-symbol cooldown and exchange/API rate limits. No martingale, leverage, margin, futures or unbounded sizing.

## Safety and release gates

- Keep Binance Spot only. API keys must have withdrawals disabled; never ask for withdrawal permission.
- Keep production LIVE execution disabled until authentication, persistent state, strategy validation, TESTNET end-to-end verification, recovery tests and device/server integration tests pass.
- A user-selected LIVE preference is not itself permission to bypass these gates.
- Server-side protective orders should be used where supported and verified; the server worker must reconcile them after reconnect.
- PAPER/backtest remains a hidden engineering validation mode, not the primary product UI.
- Never claim profitability. Publish realized net results after fees and slippage, drawdown, trade count, win rate, profit factor, exposure and data-quality status.

## Implementation sequence

1. Build the new login/security flow and replace the legacy navigation with the new workspace shell.
2. Build the AI Brain dashboard, position manager and decision journal using existing API data; add missing read-only endpoints as needed.
3. Extend indicator and signal coverage with unit tests and replay/backtest tests.
4. Add persistent server-side position/decision state and reconciliation.
5. Run automated tests, Android build, device-level QA, historical replay and a sustained TESTNET validation window.
6. Only after all gates pass, present a separate explicit LIVE activation flow with tiny configurable Spot limits and emergency stop.

## Acceptance criteria

- No dead/hidden login actions; all controls have visible labels, loading/error/success feedback.
- Username + exactly five numeric PIN digits are validated; repeated failures are rate-limited and sessions can be revoked.
- Old PAPER/Scalp navigation is absent from the primary app experience.
- AI decisions are explainable and journaled.
- Risk guard blocks stale market data, excessive spread, inadequate post-cost edge, daily loss breaches and exposure breaches.
- Disconnect/restart cannot create duplicate orders; broker state must be reconciled before new entries.
- Build and tests pass; no production trading is enabled by merely installing the APK.
