# Golden Mind AI — production architecture

## Execution path

Market Data -> Data Validation -> Strategy -> Scalping Filter -> Risk Engine -> Execution Gate -> Order Router -> Broker -> Order Lifecycle -> Protective OCO -> Position Engine -> Reconciliation -> Journal/Ledger.

## Safety invariants

1. Strategy never calls a broker directly.
2. Every new order crosses risk and execution gates.
3. LIVE requires both live_trading_enabled and live_trading_authorized.
4. LIVE cannot use the Binance TESTNET endpoint.
5. UNKNOWN broker outcomes require reconciliation and are never blindly retried.
6. A filled long Spot position requires verified protective exits or account freeze.
7. Stale/invalid market data blocks new execution.
8. Trade-rate limits are hard ceilings; target trades/hour is never a command to trade.
9. Restart/reconnect reconciles balances, positions, open orders, executions and protective orders before resume.
10. Kill switch, account freeze and circuit breaker fail closed.

## Runtime states

STARTING -> RECONCILING -> READY -> RUNNING -> DEGRADED -> FROZEN -> STOPPED

Only READY/RUNNING may submit new orders.

## Components

- Market-data layer: Binance REST/WS, freshness and bid/ask validation.
- StrategyRunner: signal generation only.
- ScalpingFilter + TradeRateLimiter: microstructure and frequency constraints.
- RiskEngine: exposure, loss, position, spread, slippage and freshness limits.
- ExecutionGate: final authorization boundary.
- OrderRouter: idempotency, lifecycle and broker submission.
- ExecutionCoordinator: broker events -> lifecycle -> ledger -> journal -> positions.
- RecoveryManager: broker-truth reconciliation and restart recovery.
- KillSwitch/emergency freeze: fail-closed stop path.
- CircuitBreaker: repeated broker/network failures stop new execution until explicitly recovered.
- SymbolRules: broker quantity/notional normalization.
- API/auth layer: authenticated control plane.

## Test pyramid

Unit -> integration -> broker contract -> authenticated TESTNET smoke -> reconnect/recovery soak -> release gate.

LIVE automation is configuration/safety validation only. Production trading is never enabled by CI.

## Release gates

- CI green.
- Safety suite green.
- TESTNET smoke green.
- Restart/reconciliation green.
- Protective OCO verified.
- No unresolved UNKNOWN orders.
- LIVE remains disabled until explicit operator authorization.

## Performance rule

Latency optimization may not bypass risk, reconciliation, idempotency or protective-exit checks.
