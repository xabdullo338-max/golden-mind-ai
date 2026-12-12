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

## Three separate Binance execution environments

The app must present three distinct, clearly labelled modes. Never silently switch credentials, balances, order history, or endpoints between them.

1. **Binance Spot Demo (user's Binance Demo Trading account)** — first-choice realistic practice mode when available to the user's account/region. The user signs into Binance Demo Trading, creates a Demo API key in its API Management area, and enters that key into Golden Mind AI's Demo connection. Use the official Spot Demo REST base URL `https://demo-api.binance.com/api` and the matching official Demo WebSocket endpoints from the current Binance documentation. Demo funds are virtual; this mode does not place real-money trades.
2. **Binance Spot Testnet** — separate developer test environment with its own Testnet API credentials and virtual balances. Use `https://testnet.binance.vision/api` and its Testnet WebSocket endpoints. Testnet balances and order history are isolated from the user's normal Binance account and may be reset periodically.
3. **Binance Spot LIVE (real account)** — implement the full production connection path and make LIVE a visible, selectable environment in the app from the first release of this feature. The user may connect and validate their real Binance account while DEMO is being tested. Saving credentials or selecting LIVE must not itself submit orders. Actual real-money order execution starts only after the user explicitly confirms the LIVE switch and turns the LIVE trading engine ON. The app must never select LIVE by default.

- Each mode has its own credential record, environment identifier, API endpoint allowlist, account snapshot, order history and status indicator. Display a persistent mode banner (DEMO / TESTNET / LIVE) on every trading screen and confirmation dialog.
- Never allow a Demo or Testnet key to be submitted to a Live endpoint, or a Live key to a Demo/Testnet endpoint. Validate the key against the selected environment before enabling controls.
- On switching modes, stop new entries in the previous mode, reconcile/cancel orders only within that same environment according to a safe verified process, and require explicit confirmation before switching. Never carry virtual balances or positions into LIVE.
- Default first connection workflow: Binance Spot Demo, with Spot Testnet available as an additional integration environment. LIVE connection setup is available separately at any time, including while DEMO is being evaluated. The user can switch to LIVE and enable real orders only after reviewing the live-account confirmation screen and passing the required safety checks.
- Binance Demo and Spot Testnet are not interchangeable. Demo is intended to provide a more realistic practice environment; Testnet is a separate developer testing network and may use independent prices/order books and periodic resets. Demo results still do not predict real trading outcomes.
- Availability of Binance Demo is region-dependent. If unavailable in the user's account/region, clearly explain this and offer Spot Testnet; do not bypass regional eligibility.

## Binance Connection Center (real Spot account integration)

- Add a dedicated Binance Connection Center in Settings with a guided setup wizard, clear connection state, permission audit, API health check, last successful sync, and safe disconnect/revoke instructions.
- The user creates the API key from their own Binance account's API Management page; Golden Mind AI does not generate or request the user's Binance credentials. Explain that the user receives an API Key and Secret Key (or configures a supported asymmetric key pair where implemented).
- Provide two separately labelled connection stages:
  1. Read-only connection for balances, account state, market/account data and order history.
  2. Spot trading permission only, enabled by the user after the read-only test succeeds and after the app explains the risks.
- Require Binance Spot trading permission only for order placement/cancellation. Never request or enable withdrawals, universal transfers, margin borrowing/repayment, margin trading, or futures permissions. Reject a key if withdrawal/transfer or disallowed permissions are detected where Binance exposes them.
- API secrets must be sent only over TLS to the authenticated backend and stored encrypted using a managed secret store/KMS or equivalent server-side encryption with strict access controls. Never store exchange secrets in Android preferences, logs, analytics, crash reports, source code, GitHub, or chat. The Android app must not directly hold production trading secrets.
- Require IP allowlisting on the Binance API key whenever supported and compatible with the deployed worker's stable outbound IP. Show the exact worker IP(s) only after deployment verifies them; never invent an IP address. If a stable IP is unavailable, do not silently claim IP restriction is active; explain the risk and keep LIVE disabled until an approved secure deployment path exists.
- Include a credential test flow: validate key format, verify account endpoint, inspect permissions, confirm Spot account access, check symbol permissions and balances, and perform a non-order connectivity test. Never submit a test buy/sell order as a connection check.
- Separate TESTNET and LIVE credentials and labels. Never reuse or silently switch keys between environments. TESTNET must be validated before any LIVE activation.
- Use Binance Spot REST/WebSocket interfaces with signed requests, server time synchronization, rate-limit handling, listen-key/user-data event monitoring, order/fill reconciliation, and reconnect recovery.
- Implement a complete LIVE connection and activation flow. Allow real-account connection and read-only balance/permission checks before the user is ready to trade. Before the first LIVE order, require a separate explicit confirmation that shows account identity, LIVE banner, permission summary, trading allocation, protected reserve, per-position limits, maximum simultaneous positions, daily loss limit, estimated fees and emergency stop. Provide a prominent LIVE engine ON/OFF switch; default OFF on every fresh install/session until explicitly enabled by the authenticated user.
- Provide immediate disconnect/revoke guidance. If compromise is suspected, freeze new orders, cancel eligible open orders only according to a verified safe procedure, and instruct the user to revoke the API key in Binance immediately.
- Regional/account eligibility and Binance product availability must be checked in the user's own Binance account. Do not bypass regional restrictions or use VPN/proxy workarounds.

## Capital allocation and protected reserve

- Provide a clear user-configurable allocation control for the total account balance: the user chooses what percentage or fixed USDT amount is eligible for trading and what amount/percentage must remain protected and unavailable to the trading engine.
- Show the split prominently: total account equity, free/available balance, amount allocated to trading, protected reserve, funds locked in open orders/positions, and currently deployable balance. Distinguish unrealized PnL from free cash so the same funds are never counted twice.
- The invariant is: trading allocation + protected reserve = configured allocatable account capital (subject to exchange-locked balances and fees); the trading engine may never use the protected reserve for new entries, averaging down, or loss recovery.
- Default to a conservative allocation until the user changes it. Require an explicit confirmation when increasing the trading allocation or reducing the protected reserve. Decreasing allocation must not force-close positions automatically; instead block new entries and reduce exposure safely as positions close, unless the user separately confirms an exit plan.
- Enforce allocation at the portfolio level and reserve funds atomically before parallel order submissions. Multiple concurrent signals must share the same remaining allocation budget.
- Position sizing is a separate limit: per-trade risk, maximum notional per position, maximum simultaneous positions, symbol concentration, total exposure and daily loss limits still apply even when trading allocation is large.
- Display the protected reserve as read-only to the bot. Do not automatically transfer, withdraw, or move funds between exchange wallets. The app only controls the trading budget available to its Spot execution engine.
- If the account balance or exchange-reported free balance changes, reconcile it before enabling new entries. If state is stale or inconsistent, freeze new entries and preserve the reserve.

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
- Keep the LIVE connection feature available, but gate actual real-money order submission on authentication, persistent state, strategy validation, at least one complete DEMO validation run, execution/reconciliation tests and device/server integration tests.
- The user may connect a real account and inspect balances before completing DEMO testing; this is read-only until LIVE engine activation is separately confirmed.
- A user-selected LIVE mode or saved API key is not itself permission to submit orders; the explicit LIVE engine switch and hard risk guard are both required.
- Server-side protective orders should be used where supported and verified; the server worker must reconcile them after reconnect.
- PAPER/backtest remains a hidden engineering validation mode, not the primary product UI.
- Never claim profitability. Publish realized net results after fees and slippage, drawdown, trade count, win rate, profit factor, exposure and data-quality status.

## Implementation sequence

1. Build the new login/security flow and replace the legacy navigation with the new workspace shell.
2. Build the AI Brain dashboard, position manager and decision journal using existing API data; add missing read-only endpoints as needed.
3. Extend indicator and signal coverage with unit tests and replay/backtest tests.
4. Add persistent server-side position/decision state and reconciliation.
5. Run automated tests, Android build, device-level QA, historical replay and a sustained TESTNET validation window.
6. Build the LIVE connection and read-only account validation alongside DEMO. After the user completes DEMO validation and all execution/reconciliation gates pass, allow explicit LIVE engine activation with user-configured Spot limits and an emergency stop.

## Acceptance criteria

- No dead/hidden login actions; all controls have visible labels, loading/error/success feedback.
- Username + exactly five numeric PIN digits are validated; repeated failures are rate-limited and sessions can be revoked.
- Old PAPER/Scalp navigation is absent from the primary app experience.
- AI decisions are explainable and journaled.
- Risk guard blocks stale market data, excessive spread, inadequate post-cost edge, daily loss breaches and exposure breaches.
- Disconnect/restart cannot create duplicate orders; broker state must be reconciled before new entries.
- Build and tests pass; no production trading is enabled by merely installing the APK.
