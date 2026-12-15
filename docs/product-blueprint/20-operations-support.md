# 20 — Business Operations & Customer Support
## Operating model
Invite-only pilot with named platform operator. Define support hours, severity levels, escalation owner, maintenance windows and incident communications before onboarding external users.

## Support workflow
Ticket includes tenant ID (internal only), request ID, app version, environment, timestamps and redacted logs. Never ask users to send API secrets, passwords or recovery codes. Support access is time-limited, purpose-bound and audited.

## Incident severity
SEV1: suspected secret compromise, cross-tenant leak, unintended order or platform-wide execution fault. SEV2: worker outage, broker reconciliation failure or widespread degraded data. SEV3: isolated feature degradation. SEV4: cosmetic issue/request.

## Runbooks
Worker stopped; broker key revoked; stale market data; unknown order; database failover; tenant access suspected; emergency stop; backup restore; mobile lost device; compromised admin.

## Pilot operations
Daily worker/queue/reconciliation review, weekly access review, monthly restore and dependency review. Publish status page only when monitored and staffed.