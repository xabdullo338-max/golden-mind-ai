# 25 — Android APK Mobile UI/UX Specification
## Platform role
Android is a secure remote control and monitoring client. The server worker performs unattended execution; Android process termination or phone shutdown does not stop a healthy authorized worker. If server, network, lease or broker authorization fails, trading pauses safely.

## Screens
Login and invitation activation; Dashboard with worker/environment/account state; Markets/watchlist; Robot list/detail with assigned strategy/account, mode, state, heartbeat, start/stop and blocker; Accounts with masked Binance identity and permission checklist; Risk Center; Orders/history; Alerts/activity; Profile, language and security.

## UX behavior
Native Kotlin + Jetpack Compose, Material 3, premium dark/gold theme, accessible touch targets and dynamic type. Bottom navigation: Home, Markets, Robot, Activity; overflow: Accounts, Risk, Settings. Emergency stop reachable from Dashboard and Robot.

## Security
Android Keystore-backed secure token storage; TLS only; cleartext disabled in release; optional biometric app unlock does not replace server authorization. Broker API secrets are never stored on device. Sensitive screens use privacy protection where appropriate.

## Offline behavior
Show last successful sync and cached data as stale. No trade/start commands offline. Financial commands require online server acknowledgement. Push notifications are informational and never authorize trades.

## Release
Signed APK/AAB, release notes, SDK policy, dependency scan, manifest review, network security config, redacted crash reporting, UI tests and device compatibility matrix. This specification does not claim a production APK exists.