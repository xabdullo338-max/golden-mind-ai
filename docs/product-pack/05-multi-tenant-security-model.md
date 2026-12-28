# Golden Mind AI — Multi-Tenant Security Model

Version 1.0 · 28 December 2026

# 05 — Multi-Tenant Security Model
Tenant identity is derived from authenticated server session, never trusted from request body. Every query is tenant-scoped; database row-level security is a second layer.

Roles: Super Admin, Tenant Admin, Trader, Analyst, Support. Support access is time-limited and audited. Enforce MFA for privileged users, short-lived access tokens, refresh rotation, session revocation, rate limits, CSRF protection, strict CORS and secure headers.

Broker secrets are encrypted with managed KMS/key vault and decrypted only inside backend adapter. Mask secrets in UI/logs. Exchange API keys must not have withdrawal permission. Test cross-tenant IDOR, stolen sessions, malicious invites, secret leakage, replay and privilege escalation.
