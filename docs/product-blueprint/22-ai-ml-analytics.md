# 22 — AI Intelligence, ML & Advanced Analytics
## Scope
AI assists research and explanation; deterministic strategy and risk services own execution decisions. V1 can use rule-based indicators and ensemble scoring; ML is not required for launch.

## Data governance
Version features, labels, training windows, source and model artifacts. Avoid look-ahead, leakage, survivorship bias and regime contamination. Maintain reproducible backtests and model registry.

## Evaluation
Walk-forward out-of-sample, purged time-series splits, calibration, precision/recall by regime, drawdown, tail loss, turnover, fees and slippage. Compare to simple baselines. Monitor drift and disable model contribution when quality degrades.

## Explainability
Each candidate shows regime, indicator evidence, confidence calibration, invalidation/stop logic and reasons for abstention. Indicators are not certainty.

## Guardrails
AI output is untrusted input. Schema validation and deterministic limits required. Prompt injection cannot change policy, tenant scope, credentials or risk. No model can enable LIVE or disable emergency stop.