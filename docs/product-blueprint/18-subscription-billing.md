# 18 — Subscription, Pricing & Billing
## Product decision
Keep V1 invite-only with no payment collection until reliability, support and cost baseline are known. Design entitlements independently from roles so billing cannot accidentally grant permissions.

## Entitlement model
Plan defines seat cap, broker-account cap, bot cap, history retention, alert channels and support tier. Tenant status and entitlement checks are server-side. Super Admin may grant time-limited trial with audit.

## Billing readiness
Future provider integration must use hosted checkout, signed webhooks, idempotent invoice processing, clear cancellation/refund policy and tax/legal review for target markets. Never store card data.

## Cost controls
Measure API/worker compute, database, market-data egress, push/email and support. Free tiers are development-only and cannot promise always-on worker availability.

## UI
Show plan, usage, renewal date, payment state and upgrade path only when billing is activated. Do not display fabricated prices or imply a subscription is purchasable before provider setup.