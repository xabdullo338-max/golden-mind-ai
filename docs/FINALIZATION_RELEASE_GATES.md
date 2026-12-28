# Golden Mind AI — Finalization & Release Gate Checklist

This checklist is the authoritative release gate. A checkbox is only marked complete when evidence is linked.

## 1. Backend and broker reconciliation
- [x] Durable pending-order registry exists.
- [x] Recovery flow reads balances, positions, open orders and execution history.
- [x] Recovery fails closed and freezes account when broker truth is incomplete.
- [ ] Reconcile actual broker positions against ledger for each account/environment in end-to-end integration tests.
- [ ] Verify allocation reservations are committed/released from broker-confirmed fills and terminal order states.
- [ ] Verify recovery after process crash, timeout-after-acceptance, partial fill and duplicate events.

## 2. Environment and account isolation
- [x] Runtime config has PAPER / TESTNET / LIVE mode guards.
- [x] LIVE requires two independent server-side flags and complete risk stack.
- [ ] Give every account an immutable environment identity in persistence and API.
- [ ] Prove PAPER, Binance TESTNET, IBKR DEMO and LIVE cannot share credentials, balances, journals, order IDs or sessions.
- [ ] Run cross-environment negative integration tests.

## 3. Backend deployment
- [x] Dockerfile and worker entrypoint exist.
- [x] Worker is disabled by default; serverless request handlers must not run a perpetual loop.
- [ ] Provision a dedicated always-on worker host and persistent production database.
- [ ] Configure encrypted secret manager/KMS, network policy, backups and restore test.
- [ ] Deploy health/metrics/logging and verify reconnect/restart recovery.
- [ ] Validate exchange reachability from the actual hosting region.

## 4. Web platform
- [ ] Implement responsive authenticated web application and tenant switcher.
- [ ] Implement Super Admin, tenant/member invitations, broker connections, strategy control, portfolio, risk, reports and audit screens.
- [ ] Add loading, empty, stale, offline and error states to every screen.
- [ ] Complete accessibility, authorization and tenant-isolation tests.
- [ ] Deploy and verify staging URL.

## 5. Android application
- [x] Android debug build workflow exists.
- [x] Android manifest now disallows cleartext HTTP traffic.
- [ ] Run latest Android unit tests and APK build.
- [ ] Configure owner-controlled protected release signing secrets.
- [ ] Test install, login, reconnect, background/foreground, process death, notification permission, font scaling and device compatibility on physical devices.
- [ ] Publish signed release only after staging and security gates pass.

## 6. Final security, QA and release
- [ ] Independent security review, dependency scan and secret scan.
- [ ] End-to-end PAPER and TESTNET acceptance suite.
- [ ] Verify emergency freeze, stop, stale-feed block, unknown-order block and audit trail.
- [ ] Verify backup restore and incident runbooks.
- [ ] Reconcile feature branch history with current main safely; do not force-push across divergent history.
- [ ] Release sign-off with artifact hash, test evidence, environment and rollback instructions.

## External inputs required
The repository cannot supply these on its own: hosting account/permissions, production database, managed secrets, broker demo credentials, protected Android keystore/signing secrets, and physical-device QA. Never paste secrets into GitHub source or chat.

## Safety policy
Spot-only. No Futures, margin, leverage, borrowing, Martingale, unlimited sizing or withdrawals. No forced trade count and no profit guarantee. LIVE stays disabled until all relevant release gates are signed off.
