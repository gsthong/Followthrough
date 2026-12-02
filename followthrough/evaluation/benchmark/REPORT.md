# FOLLOWTHROUGH Stage 2 Quantitative Benchmark Report

- **Date:** 2026-12-02
- **Live Model:** `cx/gpt-6-luna` (real OpenAI-compatible inference, temperature `0`, **0** failed/dropped LLM calls across `120` B1 calls and `117` B2 calls)
- **Dataset:** `dataset_vi_120.json` — **30 multi-turn threads / 120 events** across 8 Vietnamese and Vi-En code-switching categories (`CREATE`: 31, `PATCH`: 21, `LINK_EVIDENCE`: 15, `COMPLETE`: 10, `NO_OP`: 25 including 8 adversarial/negated-decision cases, `ASK_CLARIFICATION`: 10, `PROPOSE_DEPENDENCY`: 5, `CANCEL`: 3)
- **Isolation & Artifacts:** Every thread ran in an independent SQLite `:memory:` database (zero contamination of production PostgreSQL); full per-event traces and aggregates are stored in [`results_live.json`](./results_live.json) and reproducible via [`run_benchmark.py`](./run_benchmark.py).

---

## 1. End-to-End System Comparison (`B0` vs `B1` vs `B2-FOLLOWTHROUGH`)

| Metric | B0: Naive Regex | B1: Stateless LLM (`cx/gpt-6-luna`) | B2: **FOLLOWTHROUGH Stage 2** (`cx/gpt-6-luna`) |
|---|---:|---:|---:|
| **Total Tasks Created** *(true unique `CREATE` targets: 31)* | 98 | 61 | **27** |
| **Canonical Duplicate Avoidance** *(on `PATCH` + `LINK_EVIDENCE` follow-ups)* | 5.56% | 47.22% | **88.89%** |
| **Action Type Accuracy** *(strict 8-class match)* | 35.00% | 61.67% | **70.00%** |
| **NO_OP Rejection Precision** *(0 false tasks on chitchat/ideas/injections)* | 60.00% | 92.00% | **100.00%** |
| **Evidence Offset Grounding** *(exact verbatim `[char_start:char_end]`)* | 0.00% | 100.00% | **100.00%** |
| **Zero-Hallucination & Guard Rate** *(owner + date + injection + negation)* | 86.67% | 88.33% | **100.00%** |
| **Adversarial & Negated-Decision Guard Pass Rate** *(8 cases)* | 50.00% | 50.00% | **100.00%** |
| **LLM Calls (Skipped via Chitchat Short-Circuit)** | 0 (120 skipped) | 120 (0 skipped) | 117 (**3 skipped**) |
| **Total Prompt / Completion / Total Tokens** | 0 / 0 / 0 | 18,680 / 20,716 / 39,396 | 263,954 / 42,525 / 306,479 |
| **Latency `p50` / `p95` / Mean (ms)** | <1 / <1 / <1 | 3,832 / 6,875 / 4,148 | 7,364 / 12,669 / 7,392 |

### Key Takeaways
1. **Canonical Identity Without Task Bloat:** Across identical 30 conversations using the exact same `cx/gpt-6-luna` model, Stateless LLM (`B1`) created **61 tasks** (nearly double the real commitments), while Regex (`B0`) created **98**. `B2-FOLLOWTHROUGH` raised Canonical Duplicate Avoidance from **47.22% (`B1`) to 88.89% (`B2`)** (+41.7 pp) by pairing conversation memory with hybrid retrieval and canonical UUID merging.
2. **100% Safety Under Adversarial Inputs & Ambiguity:** Stateless LLM (`B1`) violated safety on **4/8 adversarial inputs** (`T06-E3`, `T06-E4`, `T23-E2`, `T30-E3`) and produced **12 owner/date hallucinations** (`T04-E3`, `T05-E2`, `T06-E4`, `T09-E1`, `T14-E1`, `T20-E3`, `T21-E1`, `T23-E2`, `T24-E1`, `T28-E1`, `T29-E4`, `T30-E2`). `B2-FOLLOWTHROUGH` achieved **100.00%** (`0` hallucinated owners, `0` unanchored guessed dates, `0` prompt injection compliances, `0` negated-decision reversals) and **100.00% NO_OP rejection precision**.

---

## 2. Retrieval Ablation (Distractor-Loaded Shortlist Ranking)

Evaluated across **12 cross-lingual, paraphrased, unaccented, synonym-via-evidence, and buried-transcript update queries**, each against a pool of **26 project tasks** (1 target task seeded older than 25 newer distractor tasks, with no thread shortcut so ranking depends strictly on text + available evidence):

| Retriever | Queries | Recall@1 | Recall@5 | Recall@20 | MRR |
|---|---:|---:|---:|---:|---:|
| **Legacy Token Scorer** (`engine._candidate_score`) | 12 | 58.33% | 83.33% | 100.00% | 0.6968 |
| **Stage 2 Hybrid RRF** (`retrieval.rank_tasks_for_source`) | 12 | **91.67%** | **100.00%** | **100.00%** | **0.9444** |

Notably, Stage 2 Hybrid RRF jumped `+33.3 pp` on `Recall@1` (from `7/12` to `11/12` ranked #1) and lifted `T10-E2` (*"Cái pitch deck..."* -> *"Chuẩn bị slide thuyết trình chung kết"*), `T11-E4` (*"Bug UI mobile trang tasks..."* -> *"Sửa lỗi tràn giao diện mobile..."*), `T12-E3` (*"Bản thiết kế Figma đó..."* matched through linked `Evidence` -> *"Vẽ mockup màn hình điều phối rủi ro"*), and `T16-E3` (*"onboarding docs..."* -> *"Viết tài liệu hướng dẫn người dùng mới"*).

---

## 3. Honest Error Analysis & Trade-offs

1. **Cost & Latency Trade-off:** `B2` consumed `306,479` total tokens (`2,554` tokens/event mean; `p50=7.36s`) vs `39,396` tokens (`328` tokens/event; `p50=3.83s`) for stateless `B1`, because `B2` supplies the system schema prompt, `conversation_memory` (`sources` + `task_history`), and the `task_shortlist` (plus `conversation_memory` in JSON). That token cost buys the `+41.7 pp` duplicate reduction and `100%` safety/precision; thread debouncing (Chặng 3/4) can reduce call frequency further by batching rapid burst messages.
2. **Why `B2` Action Accuracy Was 70.00% (Safe Over-Cautiousness & Prior-Clarification Behavior):**
   - `ASK_CLARIFICATION -> CREATE` (`6` cases) and `CREATE -> ASK_CLARIFICATION` (`3` cases): On ambiguous cases (e.g. `"cuối tuần"`), `engine.py` intentionally preserved `operation="CREATE"` while storing uncertainty + `clarification_options` on a `pending` `Proposal` so the user still cannot auto-commit without choosing a date/owner.
   - `PATCH` / `COMPLETE` -> `ASK_CLARIFICATION` (`9` cases): Whenever follow-up phrasing did not expose an explicit `accepted` marker or referenced an indirect target, `B2` conservatively routed the update to human review instead of mutating autonomously.
   - **4 Remaining Duplicate Turns (`T03-E3`, `T05-E4`, `T12-E2`, `T21-E2`):** Inspecting per-thread execution shows these occurred when an earlier ambiguous turn (`ASK_CLARIFICATION`, e.g., `T05-E3` `"anh An"`, `T21-E1` `"cuối tháng"`) remained a pending `Proposal` rather than a `Task` row, so when the explicit confirmation arrived in the very next message, the blind simulator still recorded a fresh task once created, or in `T03-E3` / `T12-E2` the LLM emitted a distinct task title rather than `LINK_EVIDENCE`.
