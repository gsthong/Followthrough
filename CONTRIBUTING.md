# Contributing to FOLLOWTHROUGH

Thank you for helping improve **FOLLOWTHROUGH**! This repository is licensed under the [MIT License](LICENSE).

## Repository Layout

Active product code lives under `followthrough/` (root `backend/`, `frontend/`, `data/`, `evaluation/` are legacy `BEFORE` history preserved on `archive/before` and are not modified for new features):

- `followthrough/apps/api/` — FastAPI + SQLAlchemy 2 + PostgreSQL canonical backend, AI extraction/retrieval engine, durable job worker, and outbox sink worker.
- `followthrough/apps/web/` — Next.js 16 + React 19 + TypeScript Vietnamese-first workspace UI and same-origin `HttpOnly` cookie proxy.
- `followthrough/connectors/` — Pure HTTP/webhook integration adapters (Slack, Trello, Discord, Telegram, Google Calendar).
- `followthrough/asr/` — Standalone local CPU `faster-whisper` OpenAI-compatible transcription service.
- `followthrough/evaluation/` — Vietnamese multi-turn benchmark dataset (`dataset_vi_120.json`), runner, and reproducible report.
- `followthrough/docs/` — Architecture, implementation contract, self-hosting guide, threat model, and verified checkpoints.

## Local Development Setup

Requirements: **Python 3.12** (`uv`), **Node.js >= 20.9** (`npm`), and **Docker** (PostgreSQL 16).

```sh
make install
make db
make migrate
make dev
```

Or run the 100% open-source self-hosted AI stack (PostgreSQL + Ollama + `faster-whisper` ASR + API + Workers + Web):

```sh
make oss-pull
```

See [followthrough/docs/SELF_HOSTING.md](followthrough/docs/SELF_HOSTING.md) for detailed CPU/GPU configuration and environment variables.

## Verification Checklist Before Opening a PR

Run all relevant checks from the repository root or subprojects:

```sh
# Backend lint & unit tests
cd followthrough/apps/api
uv run ruff check app tests
uv run pytest -q
# With PostgreSQL 16 running (ensure worker container is stopped during concurrency tests):
TEST_DATABASE_URL=postgresql+psycopg://followthrough:localdev@127.0.0.1:5544/followthrough uv run pytest -q

# Connectors & ASR tests
cd ../../connectors && uv run --python 3.12 --group dev pytest -q
cd ../asr && uv run --frozen --python 3.12 pytest -q && uv run ruff check app.py worker.py preload.py tests

# Frontend typecheck & production build
cd ../apps/web && npm run typecheck && npm run build
```

## Core Engineering & Truthfulness Guidelines

1. **Canonical task identity & optimistic locking:** Never bypass `expected_version`, transactional history (`TaskEvent`), or workspace/project scoping.
2. **Evidence grounding:** Extracted quotes and character offsets must match the stored `SourceEvent.text`. Never fabricate owners, dates, or citations.
3. **Truthful AI & integration states:** Missing LLM/ASR/connector credentials must surface explicit setup/unavailable states, never fake AI responses or simulated connected badges.
4. **No secrets in Git:** Never commit `.env`, `.cache/`, API tokens, private user transcripts, or recordings.
5. **Preserve existing comments and unrelated docs:** Keep changes scoped and include tests for new behavior or bug fixes.
