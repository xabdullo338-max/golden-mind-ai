# 23 — Final Product Requirements & Acceptance Criteria
## Release gates
**G1 Foundation:** architecture, migrations, environment separation, secrets, CI and runbooks reviewed.
**G2 Identity:** invitation redemption atomic; login; role/membership revocation; platform-admin separation; rate limiting.
**G3 Isolation:** real PostgreSQL non-owner role; RLS FORCE; cross-tenant API/WS/worker negative tests pass.
**G4 Broker:** credential encryption, no secret echo/log, Binance Spot PAPER adapter; TESTNET verified when provider access allows.
**G5 Execution:** durable intents, idempotency, partial fills, restart recovery, reconciliation, risk and kill switch tested.
**G6 Clients:** web and Android workflows, Uzbek/Russian/English, accessible responsive UX.
**G7 Operations:** always-on worker host, heartbeat, alerts, backup restore, incident drills, security review.
**G8 Release:** signed APK, dependency audit, no cleartext, staging evidence, owner approval.

## Mandatory negative tests
Trader cannot access another tenant; Viewer cannot mutate; Tenant Admin cannot create tenant-admin invitation; revoked membership cannot use old token; cross-tenant foreign keys fail; WS cannot leak; worker cannot lease foreign bot; secrets never appear in API/logs; duplicate command cannot duplicate order; stale data/unknown broker state blocks entries.

## Release status
Passing CI is not equivalent to these gates. PostgreSQL is not configured/applied; invitation/auth primitives are not HTTP-integrated; no real TESTNET smoke success is established. LIVE is outside V1 acceptance.