# 02 — Software Requirements Specification (SRS)
**Version:** 1.0 · **Priority:** Normative requirements

## Functional requirements
- FR-001 The platform shall support tenant-scoped workspaces and explicit memberships.
- FR-002 Super Admin shall create time-limited, one-use invitation codes; only code hashes are persisted.
- FR-003 Invite redemption shall atomically create identity, membership and consume the invitation.
- FR-004 Users shall authenticate with securely hashed passwords and short-lived signed access tokens.
- FR-005 Every tenant request shall derive tenant identity from verified server-side membership, never client-supplied tenant IDs.
- FR-006 Tenant Admin shall invite Trader and Viewer; only Super Admin may create tenant-admin invitations.
- FR-007 Users shall register Binance Spot credentials encrypted at rest; withdrawal permission is prohibited.
- FR-008 Broker credentials shall be verified server-side and never returned after submission.
- FR-009 Users shall configure strategy parameters within platform-enforced bounds.
- FR-010 Worker shall execute PAPER/TESTNET tasks independently of the Android app.
- FR-011 Orders shall be idempotent, risk-checked, reconciled and auditable.
- FR-012 Emergency stop shall prevent new entries and follow documented open-order/position policy.
- FR-013 UI shall show market-data age, broker sync status, worker heartbeat and last error.
- FR-014 Web and Android shall support Uzbek default, Russian and English.
- FR-015 Platform shall provide in-app and push/email-ready notification events (provider integration staged).

## Non-functional requirements
- Security: TLS, secure password hashing, secret encryption, least privilege, RLS, rate limits, audit trail.
- Availability: worker heartbeat and restart policy; no claim of 24/7 on free hosting.
- Performance: API p95 target under 500 ms for ordinary reads at agreed load; market stream updates without polling storms.
- Reliability: durable order intents, idempotency, broker reconciliation, bounded retries with jitter.
- Accessibility: keyboard navigation, contrast, scalable text, screen-reader labels.
- Maintainability: typed API contracts, migrations, structured logs, CI, versioned releases.
- Localization: all user-visible strings externalized; locale-aware numbers, dates and currency.

## Roles and permissions
| Capability | Super Admin | Tenant Admin | Trader | Viewer |
|---|---:|---:|---:|---:|
| Platform settings / tenant provisioning | Yes | No | No | No |
| Manage tenant members | Support | Yes | No | No |
| Broker credential lifecycle | Support metadata only | Yes | No | No |
| Strategy/bot configuration | Platform policy | Yes | Assigned scope | Read |
| Start/stop bot | Platform emergency control | Yes | Permitted bots | No |
| View tenant portfolio/orders | No raw secret access; audited support only | Yes | Assigned scope | Read |

## Acceptance
A release is acceptable only when each FR has a test or documented deferral, tenant-isolation tests pass, migration is applied to a non-owner DB role, PAPER and TESTNET smoke tests pass, and rollback/incident procedures are rehearsed. LIVE is explicitly excluded from V1 acceptance.