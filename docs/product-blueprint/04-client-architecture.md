# 04 — Frontend, Backend & Android Architecture
## Web
React + TypeScript + Vite. Feature modules: auth, overview, markets, strategy lab, bots, broker accounts, orders, portfolio, risk center, notifications, team, settings and platform administration. Use typed API client, centralized auth refresh/expiry, query caching, WebSocket event invalidation and route-level permission guards. Never trust hidden buttons as authorization.

## Android
Native Kotlin + Jetpack Compose. Retain established project authentication/backend patterns and secure token storage. Screens: Login, Dashboard, Markets, Trade (guarded), Robot, Accounts, Risk Center, Emergency Stop, Activity/Alerts, Profile and Settings. Android is a client only; background work refreshes status and sends user commands, not an independent unattended trading loop.

## Backend
FastAPI routers by domain; Pydantic request/response schemas; dependency-injected tenant principal; repositories require TenantContext; service layer enforces business invariants; broker adapters isolate provider APIs; worker has separate process entry point. Legacy global account singleton endpoints remain admin-only until replaced by tenant-scoped services.

## Shared contracts
OpenAPI is canonical. Generate/validate TypeScript and Kotlin DTOs from versioned schemas where practical. Include request ID, tenant context server-side, idempotency key, timestamps and explicit status enums. Do not leak internal stack traces.

## State model
Client state is a cache of server truth. Commands return accepted/rejected status and operation ID; final order state arrives from API/events. UI distinguishes loading, stale, offline, unknown, blocked and confirmed states.

## Build and release
Web: lint, typecheck, unit, component, accessibility smoke, production build. Android: unit, Compose UI, instrumentation, release build, signed artifact and manifest inspection. Release signing keys are stored outside GitHub source. Cleartext traffic disabled in release.