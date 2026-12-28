# Golden Mind AI — Database ERD & Data Model

Version 1.0 · 28 December 2026

# 04 — Database ERD & Data Model
Entities: Tenant, User, Membership, Invitation, Role, Permission, BrokerConnection, BrokerAccount, Environment, Strategy, StrategyVersion, TradingSession, CapitalAllocation, RiskPolicy, Order, Execution, Position, BalanceSnapshot, MarketEvent, Signal, BacktestRun, AuditEvent and Notification.

Tenant 1:N memberships, invitations, accounts, strategies and sessions. User N:M Tenant through Membership. Account 1:N orders, executions, positions and balance snapshots. Order 1:N executions.

Every tenant-owned row carries tenant_id; every trading row also carries broker_account_id and environment_id. Use DECIMAL for money, UTC timestamps, foreign keys, composite tenant uniqueness and idempotency uniqueness on (account_id, client_order_id). Audit/execution journals are append-only. Index tenant/time, account/status, symbol/event-time and session/status.
