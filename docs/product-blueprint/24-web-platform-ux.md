# 24 — Web Platform UI/UX Specification
## Navigation
Overview; Markets; Strategy Lab; Bots; Broker Accounts; Orders; Portfolio; Risk Center; Activity & Alerts; Team; Settings. Super Admin has a separate Platform Console. Tenant pages show workspace and role.

## Screens
1. Login/invitation redemption: secure form, expiry and invalid-code states.
2. Overview: account/environment status, worker heartbeat, equity only when confirmed, bots, risk, watchlist and activity.
3. Markets: Spot universe, price/change/volume/spread, freshness and detail drawer.
4. Strategy Lab: parameters with bounds, regime notes, backtest disclaimers and version history.
5. Bots: state, account/strategy, mode, start/stop, heartbeat, last decision and blockers.
6. Broker Accounts: connect wizard, permissions checklist, verify, masked fingerprint, rotate/revoke.
7. Orders: lifecycle timeline, fills, fees, filters and idempotency reference.
8. Portfolio: equity curve, balances, positions, exposure and timestamped PnL.
9. Risk Center: limits, usage, warnings, kill-switch controls.
10. Team/Settings: roles, invitations, locale, notifications and security.

## Interaction
Start requires confirmation and displays mode/account/strategy/risk. Stop and emergency stop are always reachable. LIVE is not enabled in V1. Unknown status is never green. Tables include loading, empty, stale, error and denied states.

## Visual layout
Premium dark/gold; desktop left sidebar + top environment bar + responsive 12-column content. Mobile web uses compact navigation and stacked cards. Charts label units and time range.

## Copy
Uzbek default, Russian/English translations. Avoid “AI guarantees”, “profit guaranteed” and “100 trades per hour”. Use signal, candidate, estimated, unconfirmed and blocked precisely.