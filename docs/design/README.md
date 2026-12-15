# Golden Mind AI — Premium Gold Design Kit
**Version:** 1.0 · **Purpose:** shared design language for Web and Android

## Brand idea
A disciplined AI trading terminal: premium, calm, precise and trustworthy. Gold signals intelligence and craft; dark surfaces reduce glare; green/red are reserved for financial state and safety. Avoid casino-like effects, excessive glow, decorative charts and fake performance.

## Color tokens
See [tokens.json](tokens.json). Core: background #090B0F, surface #11151B, elevated #171D25, gold #D6AE55, text #F4F5F7, muted #9AA4B2, success #2FA879, warning #E5A83B, danger #E05B61.

## Typography
Use DM Sans for interface copy and Manrope for headings where available; system sans fallback. Financial values use tabular numerals. Headings are compact, not oversized. Minimum body size 12–14 px web and 14 sp Android.

## Shape and spacing
4 px base spacing; 8/12/16/24/32 increments. Radius 8 px controls, 12 px cards, 16 px major panels. Borders are subtle and visible. Gold is an accent, not a full-screen fill.

## Screen layout
Desktop: 252 px sidebar, 72 px top bar, content max width 1500 px, 12-column grid. Tablet: collapsible sidebar. Mobile: compact top bar and bottom navigation; cards stack; tables become scrollable or card lists.

## Status semantics
- Green: verified healthy / positive result only.
- Amber: warning, stale data, pending confirmation or degraded state.
- Red: blocked, error, loss or emergency stop.
- Grey: unknown, not configured, unavailable.
Always pair color with text/icon. “Connected” is not the same as “account confirmed”; “enabled” is not the same as “worker running”.

## Components
Metric card, environment badge, worker heartbeat, connection state, market row, chart container, data table, risk utilization bar, order lifecycle, timeline, confirmation modal, inline validation, toast, empty state, skeleton, stale-data banner.

## Motion
Use 120–180 ms transitions for hover/focus and 180–240 ms for panels. Respect reduced-motion settings. Never animate critical financial values in a way that obscures changes.

## Accessibility
WCAG AA contrast target, keyboard focus, semantic labels, screen-reader status announcements, 44 px touch targets on mobile, non-color-only status. Charts need text summaries.

## Design guardrails
No fabricated PnL, account balances or win rates. Design mocks use labels such as “—” or “Demo data”. PAPER/TESTNET environment is always visible. LIVE cannot be styled as available in V1.