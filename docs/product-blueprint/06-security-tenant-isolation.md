# 06 — Multi-Tenant Security & Access Control
## Trust model
Every client, browser storage value, WebSocket query parameter, tenant ID, role and scope is untrusted until verified. Authentication identifies a user; authorization verifies active membership and permitted action on every request. Tenant context is derived from the database membership, not accepted from request body/header.

## Controls
- Argon2id/recommended password hashing via pwdlib; login rate limiting and generic failure messages.
- Short-lived JWT with issuer, audience/type, subject, user ID, tenant ID, role and expiry; refresh-token rotation/revocation design before production.
- Server-derived scopes; membership status rechecked or bounded cache with immediate revocation path.
- PostgreSQL RLS plus tenant-aware repository predicates and composite foreign keys.
- WebSocket handshake authorization and tenant-filtered event subscriptions.
- Worker leases include tenant/bot identity and fencing token; no global event fan-out.
- AES-GCM or envelope encryption for broker secrets; key rotation; fingerprint for duplicate detection.
- No secret logging, telemetry, crash report, client storage or API echo.
- CSRF protections for cookie auth; strict CORS; CSP; TLS; secure headers; dependency scanning.
- Audit privileged access, invitation creation/redemption, credential changes, bot commands and emergency actions.

## Role policy
Super Admin controls platform provisioning and global safety policy. Tenant Admin manages only their tenant. Trader operates explicitly assigned resources. Viewer is read-only. No role inheritance from a legacy `admin` string; platform admin claim must be explicitly issued by trusted configuration and revalidated.

## Threats and mitigations
IDOR → tenant-derived queries + RLS + negative tests. Role escalation → server-owned membership roles. Replay → single-use digest + row lock + atomic update. Secret theft → encryption and key separation. Duplicate order → idempotency + reconciliation. Stale worker → lease fencing. Event leakage → tenant-specific topics. Prompt injection/AI advice → AI cannot bypass deterministic risk gates.

## Release gate
Cross-tenant negative tests for every CRUD endpoint, WebSocket, background job and export; run using real non-owner DB role. Penetration test and secret scan required. Existing modules are primitives only; not yet integrated end-to-end.