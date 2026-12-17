# 20. Business Operations & Customer Support

## Purpose

Define the operational model for onboarding, supporting and safely offboarding Golden Mind AI tenants. This document is an operating specification; it does not authorize public customer onboarding before the release gates below pass.

## Roles and responsibilities

- **Platform Super Admin:** owns platform configuration, tenant lifecycle, user administration, audit review and incident coordination.
- **Tenant Admin:** manages users and broker connections within one tenant after tenant-scoped account controls are released.
- **Trader:** operates only explicitly assigned accounts and strategies after per-account authorization is implemented.
- **Viewer:** read-only access to tenant-approved reporting.
- **Support operator:** investigates support tickets without receiving broker secrets or unrestricted trading authority.

## Tenant lifecycle

1. Create a tenant with a unique lowercase tenant ID and legal/business display name.
2. Create the first tenant administrator using a strong, unique password.
3. Verify the tenant contact and support channel outside the trading system.
4. Add broker accounts only through a future encrypted credential workflow; API keys must never have withdrawal permission.
5. Validate broker connectivity in PAPER/DEMO/TESTNET and verify account reconciliation.
6. Grant user/account/strategy assignments only after tenant isolation tests pass.
7. For offboarding, disable the tenant. This disables all tenant users and invalidates their existing role-bearing tokens.

## Support process

Every support case should capture:
- ticket ID, tenant ID, affected user and affected account ID;
- UTC timestamp and user-reported symptom;
- app version, server version, operating mode and correlation/request ID;
- sanitized logs and relevant order lifecycle IDs;
- impact, severity, mitigation and final resolution.

Never request or store plaintext passwords, PINs, API secrets, session cookies, seed phrases or withdrawal credentials in tickets.

## Severity and response

| Severity | Example | Required response |
|---|---|---|
| SEV-1 | Unauthorized order, cross-tenant data exposure, credential leak | Stop affected execution, activate kill switch, preserve audit evidence, notify platform owner |
| SEV-2 | Account reconciliation failure, duplicate/unknown order state | Freeze affected account; do not resume until broker truth is reconciled |
| SEV-3 | Market data outage, worker unavailable, dashboard failure | Keep execution stopped if freshness/reconciliation gates fail; restore service |
| SEV-4 | UI defect or documentation issue without execution impact | Track and resolve in normal maintenance |

## Operational controls

- Support personnel must not be able to submit orders by default.
- All user, tenant, credential and execution administration must be auditable.
- Disable a tenant or user immediately when compromise is suspected.
- A support agent must never ask the customer to enable withdrawals, margin, leverage or Futures.
- No profit, return or trade-count guarantee may be made.

## Current implementation status

Implemented: initial Super Admin tenant/user console, user disable/password reset, tenant-wide disable, audit events, local device PIN recovery.

Not yet production-ready: tenant-scoped broker accounts, support-ticket integration, operator permissions, customer notifications, formal SLA tooling and full cross-tenant trading isolation.

## Go-live gate

Do not onboard external trading customers until PostgreSQL is configured with backups, broker-account ownership is enforced end-to-end, encrypted credential storage is integrated into runtime, and cross-tenant security tests pass.
