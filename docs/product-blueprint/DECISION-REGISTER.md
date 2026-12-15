# Golden Mind AI — Decision Register
**Decision owner:** Product/Engineering baseline · **Version:** 1.0

| Area | Decision | Rationale / consequence |
|---|---|---|
| Architecture | Modular FastAPI monolith + dedicated worker | Small-team maintainability with execution isolation |
| Source of truth | PostgreSQL | Durable tenant-scoped state and RLS |
| Coordination | Redis optional; DB outbox/leases authoritative | Avoid Redis as sole source of truth |
| Clients | React web + native Kotlin/Compose Android | Shared API, platform-native mobile UX |
| Worker | Always-on server process | Phone-off operation without Android background execution |
| Onboarding | Invite-only; high-entropy one-use codes | Controlled provisioning and auditable membership |
| Identity | Global user + tenant membership | One identity can belong to isolated workspaces |
| Roles | Platform Super Admin, Tenant Admin, Trader, Viewer | Explicit least privilege |
| Broker V1 | Binance Spot only | Limit integration surface |
| Modes | PAPER then TESTNET | Validate before any real capital |
| LIVE | Disabled; separate approval gate | Avoid accidental real-money execution |
| API keys | No withdrawal permission | Minimize credential blast radius |
| Trading | No Futures/Margin/leverage/borrowing/Martingale | V1 risk boundary |
| Strategy | Candidate signal + deterministic risk gate | AI cannot bypass controls |
| Trade frequency | No quota or guaranteed hourly count | Abstain when no valid setup |
| Risk defaults | 0.25% risk/trade; 1.5% daily stop; 3 positions; 30% total and 10% symbol exposure | Conservative pilot defaults, configurable only within policy |
| Billing | Invite-only pilot; billing deferred | Avoid charging before operating cost/reliability is known |
| Locale | Uzbek default, Russian and English | Agreed user-facing language set |
| Visual | Premium Gold | Dark charcoal, gold accent, restrained status colors |
| Secrets | Envelope/authenticated encryption; server-side only | No secret exposure to clients/support |
| Operations | Worker heartbeat, leases, reconciliation, fail-closed | Correctness over apparent availability |

## Non-decisions / deferred
- Production hosting provider and paid tier: choose only after cost, region, uptime and networking checks.
- Email/push vendors: adapter interfaces first; provider selection later.
- MFA and refresh-token rotation: required before broad public launch.
- IBKR: later phase with separate adapter and legal review.
- ML execution: not required for V1.
- LIVE risk limits: not approved or configured.

## Current implementation truth
Standalone tenant DB, tenant JWT and invitation service primitives exist. PostgreSQL migration is a draft and unapplied; these services are not yet wired to HTTP auth/routes or worker runtime. Existing web dashboard and Android screens are partial legacy clients. This register is a product decision baseline, not a claim of finished production software.