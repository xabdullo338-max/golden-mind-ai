# 13 — UI/UX Design System
## Brand direction
Premium Gold: deep charcoal/near-black surfaces, warm metallic gold accent, restrained emerald for healthy/positive, red for danger, amber for warnings. Sophisticated financial terminal—not casino, not neon overload. Use typography with strong numeric legibility.

## Tokens
- Background: #090B0F; surface: #11151B; elevated: #171D25; border: #252D38.
- Primary gold: #D6AE55; gold hover: #E7C574; text: #F4F5F7; muted: #9AA4B2.
- Success: #2FA879; warning: #E5A83B; danger: #E05B61; info: #5B9BE6.
- Radius: 8/12/16 px; spacing scale 4/8/12/16/24/32; focus ring 2 px.
- Typography: Inter or system sans; tabular numerals for financial values.

## Layout
Desktop 12-column responsive grid, left navigation rail, top bar with environment badge, central dashboard and right contextual panel where useful. Mobile collapses to bottom navigation and stacked cards. Persistent environment label PAPER/TESTNET; no ambiguous live status.

## Components
Metric card, status pill, market row, chart frame, data table, risk meter, activity timeline, confirmation dialog, empty/error/stale states, toast, skeleton, accessible form controls.

## Interaction
Destructive/financial actions require explicit confirmation and clear consequence. Start/stop shows pending then confirmed state. Disable controls only with explanatory reason. Color never sole status indicator. Keyboard and screen-reader accessible.

## Localization
Uzbek default, Russian and English. Use translation keys; do not embed text in components. Localize dates and numeric formatting; preserve provider symbols and canonical API values.