# FOLLOWTHROUGH

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](../LICENSE)

**Từ hội thoại đến thực thi. Một cam kết, một định danh, nhiều nguồn.**

Active open-source product replacing the legacy `BEFORE` prototype (preserved on branch `archive/before`). Authoritative architecture and verified status live in [`docs/MASTER_SPECIFICATION.md`](docs/MASTER_SPECIFICATION.md), [`docs/IMPLEMENTATION_CONTRACT.md`](docs/IMPLEMENTATION_CONTRACT.md), and [`docs/PROJECT_STATE.md`](docs/PROJECT_STATE.md).

---

## What Actually Exists

- **Canonical Backend (`apps/api`):** FastAPI + SQLAlchemy 2 + PostgreSQL 16 with immutable `SourceEvent`, verbatim `Evidence` offsets, `Task` optimistic `version` + `manual_locks`, `TaskEvent` audit trail, compensating `undo`, durable `Job` queue, and transactional `Outbox` sink.
- **AI Engine & Failover:** Bounded structured extraction (`json_schema` / `json_object`), 80,000-char line-aligned transcript chunking, 4-channel bilingual Vi–En hybrid RRF retrieval (`BM25` + 21 concept clusters + char 3-grams + optional dense embeddings), deterministic anchored Vietnamese date/time resolution (including trailing time phrases like `thứ 5 13h00`), keyless local OSS provider support (Ollama/vLLM/`llama-server`), and optional `LLM_FALLBACK_*` failover.
- **Vietnamese Workspace Hub (`apps/web`):** Next.js 16 + React 19 UI with same-origin `HttpOnly` cookie proxy (`/api/[...path]`), SSE realtime updates (`/v1/events/stream`), Kanban & Today views, inline task preview, 1-click clarification chips, analytics, risk/follow-up drafts, consented audio/OCR capture, and per-person `.ics` calendar export.
- **Integrations (`connectors/`):** Slack (signed Events, Socket Mode, Shortcuts, Slash Commands, Block Kit interactive buttons), Trello (canonical marker create/update/reconcile + Done-list completion pull), Google Calendar OAuth, Discord bot, and Telegram bot.
- **Local CPU ASR (`asr/`):** Isolated `faster-whisper` (`int8`) microservice with strict allowlist (`tiny`/`base`/`small`) and explicit consent enforcement.

See [`docs/FEATURE_MATRIX.md`](docs/FEATURE_MATRIX.md) for the exact capability truth table.

---

## Run Options

### 1. 100% Open-Source Self-Hosted Stack (Ollama + `faster-whisper`, No API Keys)

```sh
./scripts/oss_setup.sh
```

Or run step-by-step with `make oss-up` / `make oss-pull`. See [`docs/SELF_HOSTING.md`](docs/SELF_HOSTING.md) for GPU (`compose.oss.gpu.yaml`), model selection, and production TLS hardening.

### 2. Standard Docker Stack (BYO OpenAI-Compatible Endpoint or Manual/Demo Mode)

```sh
cp .env.example .env
docker compose build api web
docker compose up -d --wait
# Stop services while keeping persistent PostgreSQL volume:
docker compose down
```

### 3. Local Source Dev

Requirements: **Node >= 20.9**, **uv / Python 3.12**, **Docker** (for PostgreSQL 16).

```sh
make install
make db
make migrate
make dev
# Hub: http://127.0.0.1:3100 | API Docs: http://127.0.0.1:8100/docs
```

---

## Truthful Operating Modes & Privacy

- **Manual & Demo modes:** Manual CRUD/review/undo and isolated synthetic workspaces work with zero external credentials. Fixed fictional lifecycle scenarios are explicitly marked **`DEMO_FIXTURE`**.
- **Custom AI:** Requires either local Ollama (`compose.oss.yaml`) or operator-configured `LLM_BASE_URL` / `LLM_MODEL` (plus `LLM_API_KEY` for non-local hosts). Unconfigured custom input returns `503 AI_UNAVAILABLE`, never fake AI.
- **Audio & Screenshot OCR:** Require explicit `consent_to_process`. Captured transcripts/OCR text are returned as editable drafts (`ingested: false`) for user review before task extraction.
- **No secret logging:** Credentials live only in server environment variables (`followthrough/.env`, ignored by Git) and are never sent to the browser or written to logs.

---

## Verification

```sh
# Backend lint + unit + PostgreSQL tests (stop worker container before concurrency tests)
cd apps/api
uv run ruff check app tests
TEST_DATABASE_URL=postgresql+psycopg://followthrough:localdev@127.0.0.1:5544/followthrough uv run pytest -q

# Connectors & Local ASR
cd ../../connectors && uv run --python 3.12 --group dev pytest -q
cd ../asr && uv run --frozen --python 3.12 pytest -q && uv run ruff check app.py worker.py preload.py tests

# Frontend typecheck, build & E2E
cd ../apps/web
npm run typecheck
npm run build
npm run test:e2e
```

---

## Licensing

FOLLOWTHROUGH is open-source software licensed under the **[MIT License](../LICENSE)**. See [`../THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md) for third-party attributions and dependency licenses.
