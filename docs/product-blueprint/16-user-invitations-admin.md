# 16 — User Management, Invitation System & Super Admin Control
## Onboarding
Super Admin creates tenant and tenant-admin invitation. Invitation code is random, high entropy, displayed once, stored only as SHA-256 digest, expires in 72 hours by default (1 hour–30 days allowed), one redemption only. Redemption locks row and atomically creates user + membership + audit event.

## Roles
Super Admin is platform-wide and explicitly provisioned; Tenant Admin is tenant-bound. Legacy admin role does not automatically imply platform-admin. Trader and Viewer cannot issue invitations. Tenant Admin may invite Trader or Viewer only.

## Account lifecycle
Invite → redeem → password hash → membership active → login → token. Suspension/revocation invalidates sessions by membership check. Password reset and MFA are planned security extensions; recovery must not bypass tenant admin policy.

## Admin console
Platform: tenant status, plan, aggregate service health, invitation issuance/revocation, audited support actions. Tenant: members, role changes within policy, invitations, broker accounts and bot assignments. No raw API secrets visible to any admin after creation.

## Super Admin — Infrastructure & Runtime Control
Super Admin receives a dedicated **Infrastructure Control Center** in the web console. It is the only role allowed to manage platform-wide runtime configuration. Tenant Admins and ordinary users cannot see or change these controls.

### Runtime modes
- **Local Mode:** a user may run the supported local worker on their own computer or Android device for development and PAPER/TESTNET trials. It is explicitly marked device-dependent: the device must remain powered, the app/service must remain alive, and internet connectivity must be available. Mobile operating-system background restrictions may interrupt it.
- **Server Mode:** a dedicated worker runs on an approved always-on host. User devices are control/monitoring clients only; shutting down a phone or computer does not stop a healthy server worker.
- Super Admin can enable/disable availability of each mode platform-wide, set the default mode for new tenants, and view which mode each tenant/bot is using. A tenant can only select a mode that Super Admin has enabled.
- Moving a bot between modes is a controlled handover: pause new entries, persist state, reconcile open orders/positions, acquire a new worker lease, then resume only after health and risk checks. Never run two active executors for the same bot.

### Infrastructure controls
The console will expose:
- Server/provider connection status and configured deployment target; connect/disconnect provider integration through scoped credentials.
- API, database, queue/cache (if enabled), worker fleet and market-data health/readiness.
- Worker start, graceful pause/drain, resume and stop controls; per-worker heartbeat, version, uptime and last error.
- Maintenance mode, deployment/release channel selection, resource/worker capacity limits, alert destinations and operational thresholds.
- Global emergency stop and recovery workflow with mandatory reason, confirmation, audit record and clear scope (new entries vs. existing positions).
- Environment controls for local development, CI, staging PAPER, TESTNET and production PAPER. LIVE remains unavailable unless a separate release authorization process is approved.

### Security and operational boundaries
- Super Admin controls configuration and orchestration; it does not receive shell/root access to user devices and cannot read raw exchange API secrets.
- Provider credentials, encryption keys and database passwords are write-only secrets stored in a secret manager; never display them again after saving.
- Every sensitive action requires recent re-authentication (and MFA when implemented), least-privilege permission, explicit confirmation, actor/reason/timestamp audit, and where appropriate a second-person approval.
- Destructive actions (delete database, rotate encryption root key, terminate workers with open positions, enable LIVE) are not one-click controls. They require documented recovery checks and separate approval gates.
- Server/provider connection is not assumed to exist: the platform must show **Not configured** until credentials and a verified deployment target are supplied. No fake green status.
- Super Admin actions cannot bypass tenant isolation, risk gates, broker restrictions, or per-account emergency stops.

## Existing implementation
Standalone tenant JWT helper, asyncpg transaction wrapper and invitation service exist. Tenant broker-account API and TESTNET verification flow are in progress. Super Admin authentication, infrastructure control APIs, provider integration, runtime orchestration and the visual control center are **specified but not yet implemented**. Do not enable user-facing onboarding or claim a connected server until integrated and tested.
