# 17 — Broker Integrations & Multi-Market Expansion
## V1 broker
Binance Spot only. Environments PAPER and TESTNET. LIVE is disabled. API key must not have withdrawal permission; use least privilege and dedicated sub-account where appropriate.

## Adapter contract
connect/health, exchange metadata, market data, balances, open orders, order submit/cancel/query, fills, server time and rate-limit state. Normalize provider errors and precision rules. Each account adapter is tenant-bound and constructed only by worker after credential authorization.

## Credential lifecycle
Accept once over TLS; validate format; encrypt with authenticated encryption/envelope key; persist ciphertext and fingerprint; never return secret. Verify key permissions and account identity. Rotate by replace-and-reverify; revoke by disabling record and terminating sessions.

## Future expansion
IBKR and other brokers require separate legal, API, market-hours, order-type, account and certification review. Do not expose a broker selector until adapter passes conformance tests and risk semantics are aligned.

## Exclusions
No Futures, Margin, leverage, borrowing, withdrawal API or unsupported products in V1.