# Synthetic fixture lifecycle regression

Mode: DEMO_FIXTURE, not liveAI.

7/7 expected operations; 7/7 source-grounded events. One canonical UUID persisted across five lifecycle steps, final done/date2026-11-29 asserted.

Seven exact authored sample events across three scenarios, not independent semantic generalization. Fixture engine uses authored expectations. This verifies durable lifecycle mechanics, not AI extraction accuracy.

---

# Stage 2 Quantitative Benchmark (Live `cx/gpt-6-luna`, 120 Events / 30 Threads)

See full protocol, per-metric tables, retrieval ablation, and honest error analysis in [benchmark/REPORT.md](./benchmark/REPORT.md) and raw output [benchmark/results_live.json](./benchmark/results_live.json).

- **B0 Naive Regex (offline, 120 events):** `98` tasks created, `5.56%` duplicate avoidance, `60.00%` NO_OP precision, `0.00%` char-offset grounding, `50.00%` adversarial guard.
- **B1 Stateless LLM (`cx/gpt-6-luna`, 120 calls, 39,396 tokens, p50 3.83s):** `61` tasks created, `47.22%` duplicate avoidance, `92.00%` NO_OP precision, `88.33%` zero-hallucination & guard rate, `50.00%` adversarial guard (`4/8` safety failures, `12` owner/date hallucinations).
- **B2 FOLLOWTHROUGH Stage 2 (`cx/gpt-6-luna`, 117 calls + 3 chitchat skipped, 306,479 tokens, p50 7.36s):** **`27` tasks created**, **`88.89%` duplicate avoidance**, **`100.00%` NO_OP precision**, **`100.00%` char-offset grounding**, **`100.00%` zero-hallucination & adversarial/negated-decision guard (`8/8`)**.
- **Retrieval Ablation (12 cross-lingual / paraphrased / linked-evidence queries over 26-task pools):** Legacy Token Scorer `Recall@1 = 58.33%`, `Recall@5 = 83.33%`, `MRR = 0.6968` -> Stage 2 Hybrid RRF **`Recall@1 = 91.67%`**, **`Recall@5 = 100.00%`**, **`MRR = 0.9444`**.
