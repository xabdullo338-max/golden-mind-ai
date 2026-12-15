# Golden Mind AI — Windows Desktop Architecture

## Decision

Target: Windows 10/11. The first desktop runtime is **PC-local**: the trading backend and desktop terminal run on the user's computer. The Android app remains a separate companion client for a later authenticated remote-monitoring phase.

This is an additive branch based on `feat/native-four-tab-navigation`. It does not merge or rewrite the existing mobile work.

## Runtime topology

```text
Windows 10/11
  Golden Mind AI Desktop (desktop UI)
       | localhost only; authenticated session
       v
  FastAPI application (app.main:app)
       |-- market data / WebSocket
       |-- strategy engine
       |-- PAPER broker (default)
       |-- risk engine + execution gate
       |-- order lifecycle + reconciliation
       |-- SQLite journal / state
       v
  Binance Spot public market data / TESTNET (initial exchange integration)

Android companion (later phase)
       | authenticated encrypted remote channel
       v
  PC-hosted service or optional always-on relay (not part of phase 1)
```

## Desktop delivery choice

Start with a local desktop shell that serves the existing FastAPI-backed UI on loopback. Keep the trading engine in Python and keep UI concerns out of the execution core. A Windows installer/package can be added after the local runtime and shutdown behavior are tested. Avoid running a second independent trading engine in the desktop client.

## Core modules

- **Desktop shell:** launch/stop local API, show service health, open terminal window, display startup errors.
- **Terminal UI:** Overview, Super Scalping, Strategy Lab, Market Scanner, Trade Journal, Risk Center, Exchange, Settings.
- **API boundary:** authenticated HTTP + WebSocket; loopback-only by default; strict origin/CORS policy.
- **Trading core:** reuse existing `app.api`, broker adapters, strategy runner, risk engine, execution gate and journal.
- **Persistence:** existing SQLite journal on local disk; migrations and backups required before relying on it for long-running sessions.
- **Mobile companion (phase 2):** read-only status first; remote controls require explicit device pairing, short-lived tokens, TLS, revocation, audit trail and server-side authorization.

## Safety defaults (non-negotiable)

1. PAPER is the default mode. No LIVE mode is exposed in the first desktop milestone.
2. Binance Spot only. No futures, margin, leverage, borrowing or withdrawals.
3. API keys are never embedded in the UI bundle, logs, browser storage, or Android companion.
4. Local API binds to `127.0.0.1` by default, not `0.0.0.0`.
5. Any stale market data, broker disconnect, failed reconciliation, ledger drift or risk breach blocks new entries.
6. Emergency stop blocks new orders immediately; open-position handling is a separately configured and audited action.
7. Strategy modules compete in PAPER/backtest first; no automatic promotion to live execution.
8. Rate limits, exchange filters, fee, spread and slippage are included in simulation and execution preflight.

## Phased implementation

### Phase 1 — desktop foundation
- Add Windows launcher and local service lifecycle.
- Add desktop terminal shell and health/status view.
- Add smoke tests for startup, shutdown, loopback binding and PAPER-only defaults.
- Provide a developer run path before producing an installer.

### Phase 2 — trading terminal
- Wire existing authenticated endpoints to Overview, Market Scanner, Strategy Lab, Journal and Risk Center.
- Add live status updates over authenticated WebSocket.
- Add exportable trade and risk reports.

### Phase 3 — Windows packaging
- Package the desktop shell and Python runtime for Windows 10/11.
- Sign installer when a certificate is available.
- Test clean install, upgrade, uninstall, data preservation and recovery.

### Phase 4 — Android companion
- Pair phone with PC service securely.
- Start with monitoring and notifications.
- Add narrowly scoped remote pause/resume controls only after authorization, audit and reconnection tests.

## Acceptance criteria

- A clean Windows 10/11 machine can start the desktop app using documented steps.
- API is not reachable from the LAN by default.
- UI cannot bypass backend authorization or risk gates.
- Closing the UI does not silently leave an unmanaged worker; shutdown behavior is explicit and tested.
- PAPER mode and no-withdrawal/no-leverage restrictions are verified by automated tests.
- Phone monitoring is not claimed until secure pairing and remote transport are implemented and tested.

## Current implementation status

This document records the approved target architecture. It does not claim that the Windows client, installer, or Android remote pairing already exists.
