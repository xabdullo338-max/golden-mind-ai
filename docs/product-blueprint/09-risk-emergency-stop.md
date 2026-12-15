# 09 — Risk Management & Emergency Stop
## Non-negotiable gates
- PAPER/TESTNET only for V1; LIVE disabled.
- No Futures, Margin, leverage, borrowing, Martingale or withdrawal permissions.
- Risk engine runs server-side immediately before every order.
- Fail closed when account state is unconfirmed, market data stale, spread excessive, broker unavailable or worker lease invalid.

## Initial conservative defaults (configurable by platform policy)
Per-trade risk budget 0.25% equity; daily loss stop 1.5%; maximum 3 concurrent positions; total exposure 30% equity; per-symbol exposure 10%; maximum order notional set by tenant and environment. These are guardrail defaults for PAPER/TESTNET validation, not guarantees or recommendations for live capital. Platform policy may lower, never silently raise, them.

## Position sizing
Size from equity × risk fraction divided by stop distance, capped by notional/exposure/lot-size/liquidity limits. Round to exchange filters. Never increase size after a loss. Enforce minimum notional and precision rules without violating risk budget.

## Emergency stop behavior
Global and tenant kill switches; bot stop; account freeze. Stop new entries immediately, cancel eligible open entry orders, preserve audit, reconcile open orders and positions. Do not blindly market-close positions without a separately authorized policy. Show exact action and confirmation state.

## Circuit breakers
Consecutive API errors, unknown order status, stale feed, clock drift, excessive slippage, daily loss threshold, reconciliation mismatch and worker heartbeat expiry. Automatic recovery requires broker truth re-established and operator review where material.

## Audit
Persist risk decision, inputs, limits, rejected reason and actor. Test boundary conditions and race conditions.