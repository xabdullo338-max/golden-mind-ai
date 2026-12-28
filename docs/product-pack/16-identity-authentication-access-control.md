# Golden Mind AI — Identity, Authentication & Access Control

Version 1.0 · 28 December 2026

# 16 — Identity, Authentication & Access Control
Email/password with verified email, MFA for privileged roles, recovery, session rotation and revocation. PIN is convenience unlock, not sole authentication. Role-based permissions combine with tenant/account ownership checks on every endpoint.

Invitations are single-use, expiring, tenant-bound and revocable. Hash PIN/password using modern password hashing, rate-limit attempts and record login/role/invitation/broker/risk/environment/trading actions in audit log.
