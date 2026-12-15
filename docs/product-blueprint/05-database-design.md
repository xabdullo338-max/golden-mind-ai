# 05 — Database Design & ER Model
## Core entities
- tenants(id, name, status, created_at)
- users(id, username, email, password_hash, disabled, platform_role)
- tenant_memberships(tenant_id, user_id, role, status)
- invitations(id, tenant_id, created_by, token_hash, role, expires_at, redeemed_at, redeemed_by)
- broker_accounts(id, tenant_id, broker, environment, encrypted credentials, fingerprint, status, live_authorized)
- strategy_configs(id, tenant_id, strategy_key, config, enabled)
- bot_instances(id, tenant_id, broker_account_id, strategy_config_id, mode, state, lease/heartbeat)
- order_intents(id, tenant_id, bot_id, idempotency_key, client_order_id, payload, status)
- orders/fills/positions/balances snapshots, risk_events, audit_events, notifications, worker_leases, outbox_events.

## Integrity
Composite tenant foreign keys prevent cross-tenant references. Unique constraints scope idempotency keys to tenant/bot. Monetary quantities use NUMERIC with explicit precision, never binary float as durable accounting truth. Store timestamps in UTC. Preserve raw provider payload only when redacted and retention-approved.

## RLS
Enable and FORCE RLS for all tenant-owned tables. Policies compare tenant_id to transaction-local app.tenant_id. Platform-admin access is a separate, narrow audited path. Application role must not own tables, be superuser or have BYPASSRLS. Global users are not exposed without membership checks.

## Migration status
The existing 0001 migration is a foundation draft and contains tenants, users, memberships, invitations, broker_accounts, strategy_configs, bot_instances and tenant_audit_events. It is not yet applied and does not yet contain the full operational order/position/outbox schema described here. Next migration must add those tables, constraints and RLS before runtime wiring.

## Retention and backup
Audit/security events retained per policy; market candles use configurable retention; order/fill ledger is durable. Encrypted backups, restore drills and point-in-time recovery are required before production.