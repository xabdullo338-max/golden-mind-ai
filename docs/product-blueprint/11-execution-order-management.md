# 11 — Trading Execution Engine & Order Management
## Lifecycle
Candidate → risk approved → durable intent → submitted → acknowledged → partially filled/filled/canceled/rejected/unknown → reconciled. Every transition is timestamped and audited.

## Idempotency
Generate stable client order ID per intent; unique DB constraint per tenant/account. Persist intent before network call. On timeout, query broker by client order ID before retrying. Never blindly resubmit unknown orders.

## Adapter
Binance Spot adapter maps normalized order model to provider filters, signing, request limits and error classes. Validate tick size, step size, min/max quantity, min notional, balances and symbol status. API key requires Spot trading only, no withdrawals; permissions verified by operator checklist.

## Reconciliation
On startup and periodically compare open orders, fills, balances and positions. Broker truth supersedes cached state. Mismatch freezes new entries and alerts. Partial fills update weighted average price and fees. Cancellation is not assumed until confirmed.

## Safety
Order execution requires valid worker lease, active bot, valid tenant membership, confirmed account, fresh data, passing risk and inactive kill switches. Direct legacy order route remains admin-only and not a tenant trading path.

## Test plan
Timeout-after-accept, duplicate event, partial fill, cancel race, insufficient balance, exchange filter rejection, rate limit, network partition, process restart and reconciliation mismatch.