# Golden Mind AI — Order Execution & Reconciliation

Version 1.0 · 28 December 2026

# 12 — Order Execution & Reconciliation
Lifecycle: CREATED → VALIDATED → RESERVED → SUBMITTED → ACKNOWLEDGED → PARTIALLY_FILLED/FILLED/CANCELED/REJECTED/UNKNOWN. UNKNOWN requires broker lookup; never blindly retry.

Use stable client order IDs and broker state lookup before retry. Record each fill once with exchange trade ID, quantity, price, fee asset/amount and event time. Derive positions from fills, not requested quantity.

On startup, reconnect, timeout and scheduled interval compare balances, open orders, executions and positions with local journal. Mismatch freezes new entries. Verify protective exit quantity; if protection is not confirmed, freeze and alert.
