# Golden Mind AI — Risk Management & Capital Protection

Version 1.0 · 28 December 2026

# 10 — Risk Management & Capital Protection
Hard boundaries: Spot only; no leverage, margin, Futures, borrowing, Martingale, unlimited sizing or withdrawals.

Controls: per-trade risk, max notional, max positions, symbol/correlation caps, aggregate exposure, daily loss, loss-streak cooldown, max spread/slippage and stale-data threshold. User allocation may be fixed USDT or percentage; remaining amount is protected reserve. Reservations must be atomic/idempotent. Allocation reduction cannot undercut committed capital or silently liquidate positions.

Freeze new entries on loss breach, broker errors, unknown order, reconciliation mismatch, stale feed or failed protective exit. Display equity, allocation, reserve, reserved/deployed/available, open risk, PnL, drawdown, loss streak and last reconciliation time.
