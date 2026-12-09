# FOLLOWTHROUGH

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![CI](https://github.com/gsthong/momebeo/actions/workflows/ci.yml/badge.svg)](https://github.com/gsthong/momebeo/actions/workflows/ci.yml)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB.svg)](followthrough/apps/api/pyproject.toml)
[![Next.js 16](https://img.shields.io/badge/Next.js-16-000000.svg)](followthrough/apps/web/package.json)

**Từ hội thoại đến thực thi. Một cam kết, một định danh, nhiều nguồn.**
*(From conversation to execution. One canonical commitment, one identity, across every source.)*

FOLLOWTHROUGH is an **open-source, MIT-licensed, Vietnamese-first** AI commitment & execution workspace. It turns naturally occurring meetings, chats, voice recordings, and screenshots into **evidence-grounded canonical tasks, decisions, and dependencies**—preventing duplicate tickets while keeping humans in control via optimistic versioning, manual field locks, and auditable history.

> **Why FOLLOWTHROUGH?** Unlike stateless meeting summarizers that spawn duplicate tasks every time a deadline shifts in Slack or chat, FOLLOWTHROUGH pairs **4-channel bilingual Vi–En hybrid retrieval (RRF)** with a **deterministic policy & versioned mutation engine**, achieving **88.89% duplicate avoidance** (vs. 47.22% for a stateless LLM on the same model) and **100% zero-hallucination/adversarial guard pass rate** on our 120-event Vietnamese multi-turn benchmark ([benchmark report](followthrough/evaluation/benchmark/REPORT.md)).

---

## Core Capabilities

- **One Canonical Task Across Sources:** A commitment created in a meeting keeps its UUID and `TaskEvent` audit trail when revised in chat, referenced elsewhere (`LINK_EVIDENCE`), blocked by a dependency, or synced to Trello/Calendar.
- **Exact Evidence Grounding & Manual Locks:** Every AI proposal links verbatim quotes and character offsets `[char_start:char_end]` back to the immutable `SourceEvent`. Manual human edits lock fields against silent AI overwrites; `undo` is a compensating transaction.
- **100% Open-Source Self-Hostable AI Stack:** Run completely offline with **zero paid API keys** using `compose.oss.yaml` (**Ollama** `qwen2.5:7b` + `nomic-embed-text` + local CPU **`faster-whisper`** ASR), or point to any OpenAI-compatible endpoint with optional `LLM_FALLBACK_*` failover.
- **Vietnamese-First Workspace Hub (Next.js 16):** *Hôm nay* (Today brief + analytics + execution risk/follow-up drafts), *Inbox AI* (1-click owner/date clarification chips), *Công việc* (Kanban + inline quick preview), *Luồng công việc / Nhân sự* (DAG + read-only HR review queue), *Cuộc họp*, *Quyết định*, *Ghi nhận* (text, transcript `txt/md/vtt/srt`, consented audio ASR & screenshot OCR), and per-person `.ics` calendar export.
- **Opt-In Connectors:** Shared canonical adapters for **Slack** (Events, Socket Mode, Shortcuts, Slash Commands, Block Kit approvals), **Trello** (idempotent outbox + Done-list completion pull), **Google Calendar** (OAuth), **Discord**, and **Telegram**.

---

## Quick Start

### Option A: 100% Open-Source Local Self-Host (Zero API Keys)

Runs PostgreSQL 16 + Ollama (LLM & Embeddings) + `faster-whisper` (local CPU ASR) + FastAPI API/Workers + Next.js Hub:

```sh
make oss-pull
```

For NVIDIA GPU acceleration: `USE_GPU=1 ./followthrough/scripts/oss_setup.sh`.
See the full [Self-Hosting Guide](followthrough/docs/SELF_HOSTING.md) for model sizing, HTTPS/Caddy, and backup steps.

### Option B: Docker Compose (With Your OpenAI-Compatible Endpoint or Demo Mode)

```sh
cd followthrough
cp .env.example .env   # optional: configure LLM_BASE_URL / LLM_MODEL / LLM_API_KEY
docker compose up -d --build --wait
```

### Option C: Local Dev Without Containerized App/Web

```sh
make install
make db
make migrate
make dev
```

- **Web Workspace:** `http://127.0.0.1:3100`
- **API & OpenAPI Docs:** `http://127.0.0.1:8100/docs`
- **Readiness Check:** `http://127.0.0.1:8100/ready`

Manual CRUD, isolated synthetic demo workspaces, and `DEMO_FIXTURE` scenarios work even without an LLM configured. Custom AI extraction requires either local Ollama (`compose.oss.yaml`) or a configured OpenAI-compatible endpoint.

---

## Architecture

```text
Inputs (Web / Transcript / Audio ASR / Vision OCR / Slack / Discord / Telegram)
   │
   ▼
Immutable SourceEvent + Explicit Consent ──► Durable PostgreSQL Job Queue
                                                     │
                                                     ▼
   Hybrid Vi–En Retrieval (BM25 + Concepts + 3-grams + Dense Embeddings)
                                                     │
                                                     ▼
   Structured LLM Extraction (Primary + Optional Fallback) ──► Deterministic Policy & Date/Owner Validator
                                                                      │
                                  ┌───────────────────────────────────┴───────────────────────────────────┐
                                  ▼                                                                       ▼
                       Human Review Inbox (HITL)                                             Canonical Task Transaction
                                                                                           (Task + Evidence + TaskEvent + Outbox)
                                                                                                          │
                                                                                                          ▼
                                                                                           Trello / Google Calendar Sync Workers
```

Repository layout (active product is under `followthrough/`; `archive/before` holds legacy `BEFORE` history):
- `followthrough/apps/api/` — FastAPI, SQLAlchemy 2, PostgreSQL migrations, AI engine, worker & outbox sink
- `followthrough/apps/web/` — Next.js 16 / React 19 TypeScript workspace & same-origin `HttpOnly` proxy
- `followthrough/connectors/` — Pure Python adapters (`slack`, `trello`, `google_calendar`, `discord`, `telegram`)
- `followthrough/asr/` — Bounded CPU `faster-whisper` transcription microservice
- `followthrough/evaluation/` — 120-event Vietnamese multi-turn benchmark & reproducible evaluation scripts
- `followthrough/docs/` — [Implementation Contract](followthrough/docs/IMPLEMENTATION_CONTRACT.md), [Self-Hosting](followthrough/docs/SELF_HOSTING.md), [Feature Matrix](followthrough/docs/FEATURE_MATRIX.md), [Threat Model](followthrough/docs/THREAT_MODEL.md), [Project State](followthrough/docs/PROJECT_STATE.md)

---

## Contributing, Security & License

- **License:** [MIT](LICENSE) — see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for third-party attributions.
- **Contributing:** See [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
- **Security:** Please report vulnerabilities privately per [SECURITY.md](SECURITY.md).

<details>
<summary>MoMo Tech Contest 2026 Judge Quick Reference (archived submission links)</summary>

- Public intro page: `https://followthrough.3-107-40-202.sslip.io/gioi-thieu` (deployment runbook: [DEMO.md](followthrough/docs/DEMO.md))
- One-page judge guide: [FOLLOWTHROUGH_User_Guide_A4.pdf](followthrough/submission/FOLLOWTHROUGH_User_Guide_A4.pdf) · [HUONG_DAN_GIAM_KHAO.txt](followthrough/submission/HUONG_DAN_GIAM_KHAO.txt)

</details>
