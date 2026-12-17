# 24. Web Platform — All Screens Design

## Design direction

Dark professional trading terminal; restrained gold accent for platform identity, blue for neutral actions, green for healthy/positive states and red for destructive/safety actions. Layout must remain readable on desktop and mobile. Never use color alone to communicate a risk state.

## Navigation map

### Public and authentication
1. **Login:** backend URL (where configurable), username and password; no broker secret fields.
2. **Session state:** signed-in role, token expiry/reauthentication and logout.
3. **Access denied:** clear explanation when the role lacks permission.

### Platform Super Admin
4. **Overview:** service health, worker state, database status and active incident banner.
5. **Tenant directory:** create, search, inspect and disable tenants.
6. **Tenant detail:** tenant status, user list, audit history and future broker-account assignments.
7. **User directory:** create tenant admin/trader/viewer, disable user and reset password.
8. **Audit log:** actor, action, target, tenant and UTC timestamp.
9. **Platform settings:** deployment mode, safe feature flags, health checks and release information. Secrets are never displayed.

### Tenant workspace (future, after isolation)
10. **Tenant dashboard:** only the signed-in tenant's account and portfolio.
11. **Broker connections:** connect Binance Spot Testnet or supported broker DEMO account; show masked key fingerprint and connection state only.
12. **Strategy library:** strategy name, version, parameters, status and risk summary.
13. **Bot control:** start/stop, mode, reconciliation state and kill-switch state.
14. **Market intelligence:** symbol universe, trend, volatility, spread, volume and signal reason.
15. **Portfolio:** balances, open positions, exposure and PnL.
16. **Orders:** pending, filled, canceled, rejected and unknown lifecycle states.
17. **Risk center:** per-trade risk, daily loss, max exposure, consecutive-loss guard and account freeze.
18. **Backtesting:** dataset range, fees, slippage, drawdown and reproducibility metadata.
19. **Reports:** tenant-only trade journal, performance and downloadable summaries.
20. **Tenant settings:** users, sessions, notifications and support details.

## Current implementation

- /admin serves the initial Super Admin console.
- The console supports tenant creation/list/disable, tenant-user creation/list/disable, password reset and audit history.
- The console also displays server/worker/reconciliation/kill-switch state and provides guarded bot start/stop, emergency stop and kill-switch reset controls.
- /terminal serves the current desktop trading terminal.
- Tenant trading workspace screens listed above are target designs only until tenant account ownership and isolation are complete.

## Interaction rules

- Every destructive action requires a confirmation step.
- Disabled/unknown/unreconciled account states must be prominent.
- Bot start is unavailable unless the account is reconciled and all safety gates pass.
- LIVE mode must not appear as an available action in the current release.
- Never display API secrets, passwords, PINs or session cookies.
- Empty/error/loading states must be explicit; never fabricate market or portfolio data.
- The current role must be visible and permission boundaries must be enforced by the API, not merely hidden in the UI.
