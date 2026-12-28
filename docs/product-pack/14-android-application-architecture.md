# Golden Mind AI — Android Architecture

Version 1.0 · 28 December 2026

# 14 — Android Architecture
Compose UI → ViewModels → typed API repository → authenticated backend. Local storage may hold non-secret preferences and PAPER journal only. Screens: Dashboard, Market, AI Intelligence, Accounts, Portfolio, Bot Control, Risk Center, Order History, Backtest, Reports and Settings.

Use secure session storage, biometric/device credential where supported and rate-limited 5-digit convenience PIN. Never store broker secrets on device. Show cached data with stale timestamp; disable new authorization offline. Server worker, not phone process, provides continuous execution.
