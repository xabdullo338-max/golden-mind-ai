# Golden Mind AI — Broker Integration

Version 1.0 · 28 December 2026

# 11 — Broker Integration
Common adapter: connect, health, balances, symbol rules, submit/cancel, open orders, executions, positions and reconciliation. Binance Spot first; IBKR separately validated.

PAPER, Binance TESTNET, IBKR DEMO and LIVE use separate endpoints, credentials, accounts, balances and journals. Environment is immutable for active session. Credentials are write-only, encrypted, rotatable and least-privileged. Test filters, precision, min notional, rate limits, partial fills, timeout-after-acceptance, disconnect and reconnect.

If a host region cannot reach an exchange endpoint, show provider/error; never silently change execution environment. Market-data fallback is read-only.
