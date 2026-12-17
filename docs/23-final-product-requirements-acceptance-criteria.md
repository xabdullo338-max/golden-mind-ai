# 23. Final Product Requirements & Acceptance Criteria

## Product definition

Golden Mind AI is a safety-first Binance Spot trading control platform with a web control plane, an Android companion, an always-on server runtime and future tenant-isolated broker accounts.

## Supported modes

- **PAPER:** simulated execution; no exchange order is placed.
- **TESTNET:** Binance Spot Testnet only.
- **DEMO:** supported only where the broker provides a verified paper/demo environment.
- **LIVE:** disabled by default and outside the current release acceptance scope.

No Futures, Margin, leverage, borrowing, withdrawal permission or Martingale.

## Functional requirements

### Identity and control plane
- Environment-configured platform Super Admin.
- Tenant create/list/disable.
- Tenant user create/list/disable and password reset.
- Audit events for administrative changes.
- Role-bearing tokens revalidated against active identity and token version.
- Tenant admins, traders and viewers cannot access the global broker account.

### Broker and execution
- Binance Spot adapter and IBKR adapter boundary.
- Account reconciliation before order submission.
- Idempotent client order IDs and durable order lifecycle journal.
- Kill switch, circuit breaker, daily loss and exposure limits.
- Broker credentials encrypted at rest and never returned to clients.
- Every broker account has one tenant owner and explicit user assignments before multi-tenant trading is enabled.

### Server
- Always-on host with restart policy.
- API and worker share one runtime in this release; only one worker instance per broker account.
- Private API port and TLS reverse proxy for remote access.
- PostgreSQL for hosted identity/tenant state.
- Persistent backups and tested restore procedure.

### Android
- Username/password server login.
- Five-digit device-local quick-unlock PIN after login.
- PIN verifier protected by Android Keystore, temporary lockout after repeated failures and password re-authentication recovery.
- Market, bot, risk and order-history views.
- Local PAPER mode clearly identified as phone-local and not a remote server worker.

## Acceptance criteria

| Area | Acceptance condition | Current status |
|---|---|---|
| Python quality | Full pytest suite passes on Ubuntu and Windows | Previous run: 298 passed on both; latest extended suite pending |
| PostgreSQL | Integration tests pass against PostgreSQL service | Added; latest CI pending |
| Docker | Compose validates and image builds | Passed on current feature branch before latest test-only commits |
| Android | Unit tests pass and debug APK artifact uploads | Passed on APK build #170 |
| Android release | Signed release APK builds with protected signing secrets | Pending signing secrets |
| Super Admin | Tenant/user management and audit UI/API work | Implemented; integration CI pending |
| Tenant trading isolation | No cross-tenant reads or orders | Not implemented; trading remains blocked for tenant roles |
| Remote worker | Worker survives phone shutdown while server remains online | Architecture/config prepared; actual VPS deployment not provisioned |
| Binance TESTNET | Authenticated order lifecycle verified in allowed server region | Not passed; previous HTTP 451 |
| LIVE | Separate security review and explicit authorization | Disabled; not in acceptance scope |

## Release decision

The current branch is a development/validation release, not a production multi-tenant trading release. External tenant trading and LIVE execution remain blocked until all relevant acceptance conditions pass.
