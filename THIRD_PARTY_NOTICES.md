# Third-party notices and provenance

This file is an attribution inventory for **FOLLOWTHROUGH**; it does not relicense third-party dependencies. Exact installed versions are pinned by `followthrough/apps/api/uv.lock`, `followthrough/connectors/uv.lock`, `followthrough/asr/uv.lock`, and `followthrough/apps/web/package-lock.json`. Original licenses remain with their respective authors.

## Project License

Project-authored code in this repository is licensed under the **MIT License** — see [LICENSE](LICENSE).

## Core Runtime & Development Dependencies

| Component | Purpose | Upstream license / note |
|---|---|---|
| Next.js, React, React DOM, TypeScript | Web workspace UI & same-origin cookie proxy | MIT |
| Node.js | Frontend runtime/build container | MIT plus bundled notices |
| `@types/node`, `@types/react`, `@types/react-dom` | TypeScript definitions | MIT |
| Playwright / `@playwright/test` | Browser E2E verification | Apache-2.0 (Chromium carries own notices) |
| FastAPI, Pydantic, `pydantic-settings`, SQLAlchemy | Canonical backend API, schemas & ORM | MIT |
| `psycopg[binary]` | PostgreSQL 16 synchronous driver | LGPL-3.0 |
| `httpx` | Outbound HTTP transport for LLM/connectors | BSD-3-Clause |
| Uvicorn, Starlette | ASGI runtime & HTTP toolkit | BSD-3-Clause |
| `python-multipart` | Bounded multipart upload parsing | Apache-2.0 |
| `slack-sdk` | Slack Web/Socket Mode SDK | MIT |
| `discord.py` | Optional Discord bot adapter | MIT |
| `faster-whisper`, CTranslate2 | Optional local CPU ASR (`followthrough/asr/`) | MIT (plus PyAV LGPL/BSD notices) |
| PostgreSQL 16 (`postgres:16-alpine`) | Canonical database & durable job/outbox queues | PostgreSQL License |
| Ollama (`ollama/ollama`, optional in `compose.oss.yaml`) | Optional local LLM & embedding server | MIT (model weights carry their own licenses) |
| `pytest`, Ruff, `uv` | Test runner, linter, Python package manager | MIT / MIT / MIT OR Apache-2.0 |
| Docker Compose | Local & self-hosted orchestration | Apache-2.0 |

## Project-Authored & Synthetic Assets

- **FOLLOWTHROUGH** name, layouts, CSS, evaluation datasets (`followthrough/evaluation/`), and fixture scenarios (`followthrough/fixtures/scenarios.json`) are project-authored synthetic material. No official MoMo logo or endorsement is claimed, and no real customer records or private chats are included.
- **External models & weights:** No LLM or ASR model weights are committed to Git. Operators choose compatible local models (e.g. Ollama `qwen2.5:7b` / `nomic-embed-text`, `faster-whisper` `tiny`/`base`/`small`) or external OpenAI-compatible APIs and are responsible for reviewing each model's license and terms.
- **Coding assistance disclosure:** Initial product implementation and documentation were assisted by coding agents (DeepSeek Harness `cx/gpt-6.1-sol` and Antigravity), then reviewed, modified, and verified with automated tests.
