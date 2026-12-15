# 16 — User Management, Invitation System & Super Admin Control
## Onboarding
Super Admin creates tenant and tenant-admin invitation. Invitation code is random, high entropy, displayed once, stored only as SHA-256 digest, expires in 72 hours by default (1 hour–30 days allowed), one redemption only. Redemption locks row and atomically creates user + membership + audit event.

## Roles
Super Admin is platform-wide and explicitly provisioned; Tenant Admin is tenant-bound. Legacy admin role does not automatically imply platform-admin. Trader and Viewer cannot issue invitations. Tenant Admin may invite Trader or Viewer only.

## Account lifecycle
Invite → redeem → password hash → membership active → login → token. Suspension/revocation invalidates sessions by membership check. Password reset and MFA are planned security extensions; recovery must not bypass tenant admin policy.

## Admin console
Platform: tenant status, plan, aggregate service health, invitation issuance/revocation, audited support actions. Tenant: members, role changes within policy, invitations, broker accounts and bot assignments. No raw API secrets visible to any admin after creation.

## Existing implementation
Standalone tenant JWT helper, asyncpg transaction wrapper and invitation service exist. They are not yet wired to HTTP login/registration or FastAPI lifecycle. PostgreSQL migration is draft and unapplied. Do not enable user-facing onboarding until integrated and tested.