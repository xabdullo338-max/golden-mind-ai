# 25. Android APK — All Screens Design

## Design direction

Native Jetpack Compose application with a dark navy background, clear card hierarchy, high-contrast typography and restrained gold/blue accents. Primary actions must be large enough for touch use. Critical safety actions must be visually distinct and require explicit confirmation where appropriate.

## Screen inventory

1. **Login:** backend URL, username and password. API secrets are never entered into the Android app.
2. **Device PIN setup:** create and confirm a five-digit local quick-unlock PIN after successful server login.
3. **Device PIN unlock:** masked numeric input, temporary lockout after repeated failures and password re-authentication recovery if PIN is forgotten.
4. **Dashboard:** online/offline state, server mode, account reconciliation and bot status.
5. **Market:** selected Spot pairs, current price, bid/ask, spread and freshness.
6. **Market Intelligence:** ranked opportunities, trend context, volatility, relative volume and signal explanation.
7. **Accounts:** assigned accounts only, broker/mode, masked identity, enabled state and reconciliation status.
8. **Portfolio:** cash, equity, positions, realized/unrealized PnL and exposure.
9. **Bot control:** start/stop, worker status, mode, last update and safety-gate explanation.
10. **Risk Center:** daily loss, per-trade risk, exposure, consecutive losses and kill switch.
11. **Order history:** client order ID, symbol, side, filled quantity, average price and lifecycle status.
12. **Backtest:** strategy version, dataset period, fees/slippage, drawdown and results.
13. **Settings:** backend URL, account selection (only assigned accounts), notifications and logout.
14. **Phone-local PAPER:** local virtual balance, market monitoring and explicit warning that the process stops if Android terminates it.

## Security behavior

- The server token is encrypted in Android Keystore-backed storage.
- The five-digit PIN is device-local only; it is not sent to the API and is not a replacement for the server password.
- PIN verifier uses HMAC under a non-exportable Android Keystore key.
- Five failed PIN attempts trigger a temporary lockout.
- The app returns to the PIN gate when it moves to the background and is resumed.
- Forgotten PIN recovery clears the local session and requires full server re-authentication.
- Logout clears the stored server token.
- No exchange API secret, withdrawal permission or seed phrase is stored in the app.

## Current implementation

Implemented screens include login, device PIN setup/unlock, market, bot, risk, accounts/order history and phone-local PAPER mode. The Android debug APK workflow passed and uploaded artifact golden-mind-ai-debug-apk in run #170.

## Remaining Android work

- Wire the new tenant/account assignment model to Android after server-side ownership enforcement is complete.
- Add a dedicated Super Admin entry point only for the platform role.
- Add persistent remote-worker status and robust reconnect UX.
- Add UI instrumentation tests on physical Android devices.
- Complete signed release APK using owner-controlled signing secrets.
- Validate Android background behavior across device vendors; phone shutdown must not be represented as a way to keep a local process running. Remote trading requires the always-on server.
