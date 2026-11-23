# Measured synthetic evaluation

Generated: 2026-11-23T06:29:54.855901+00:00

All cases are fictional. This is a local rules-only regression benchmark, not a live-AI accuracy claim.

| Method / split | N | Precision high | Recall high | F1 high | Benign FPR | Ambiguous abstention |
|---|---:|---:|---:|---:|---:|---:|
| B0_keyword / all | 72 | 0.556 | 0.833 | 0.667 | 0.667 | 1.000 |
| B0_keyword / development | 48 | 0.500 | 0.750 | 0.600 | 0.750 | 1.000 |
| B0_keyword / test | 24 | 0.667 | 1.000 | 0.800 | 0.500 | 1.000 |
| B2_grounded_rules_fallback / all | 72 | 1.000 | 0.833 | 0.909 | 0.000 | 0.167 |
| B2_grounded_rules_fallback / development | 48 | 1.000 | 0.750 | 0.857 | 0.000 | 0.250 |
| B2_grounded_rules_fallback / test | 24 | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 |

Exact quote grounding: 132/132 validated quoted items.

Observed local rule latency p50=1.01 ms, p95=2.03 ms; not AI/provider/network latency.

B1 single-pass live LLM: NOT RUN. Live AI temporal hybrid: NOT RUN.

## Limitations

72 authored synthetic cases from 18 correlated template families; 48 development/24 family-held-out cases. Rule-only timeline, not contextual model-prefix analysis. No real-world generalization or prevention guarantee. B1 and live hybrid not run. first_alert is first caution-or-high according to backend, not guaranteed first high-concern. This is an iterative regression rerun after initial aggregate outcomes were observed (preserved in results_initial.json), not a blind independent validation.

Missing metrics: Real-world performance; Live AI latency and cost; Sensitive-action amount exact-match dataset; Live-LLM per-prefix lead time; Independent human UX study.
