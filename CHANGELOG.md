# Changelog

All notable changes to **FOLLOWTHROUGH** are documented in this file.

## [1.0.0] — 2026-12-09 (Open-Source Self-Hosted Release)

### Added
- **MIT Open-Source License & Governance:** Added `LICENSE` (MIT), `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, issue/PR templates, Dependabot config, and updated `THIRD_PARTY_NOTICES.md`.
- **100% Open-Source Self-Hosted Docker Stack (`followthrough/compose.oss.yaml` & `followthrough/compose.oss.gpu.yaml`):**
  - Integrated local **Ollama** (`qwen2.5:7b` LLM + `nomic-embed-text` dense embeddings) and local CPU **`faster-whisper`** ASR service (`followthrough/asr/`) with `preload.py` and `scripts/oss_setup.sh` (`make oss-up` / `make oss-pull`).
- **Keyless Local AI & LLM Failover (`followthrough/apps/api/app/config.py`, `extraction.py`, `assistant.py`, `ocr.py`, `retrieval.py`):**
  - Allowed empty `LLM_API_KEY` / `EMBEDDING_API_KEY` for local/container endpoints (`localhost`, `127.0.0.1`, `::1`, `ollama`, `vllm`, `llama`, `llama-server`, `host.docker.internal`) while still requiring keys for remote hosts.
  - Added bounded `LLM_FALLBACK_*` failover for extraction and grounded workspace assistant when primary LLM times out or returns `5xx`.
- **Self-Hosting Documentation (`followthrough/docs/SELF_HOSTING.md`):** Added complete CPU/GPU setup, Ollama model selection, ASR preloading, TLS/Caddy, and backup instructions.
- **CI Validation:** Added `followthrough/asr` unit tests + Ruff lint and `docker compose config` validation for OSS overrides in `.github/workflows/ci.yml`.

### Fixed
- **Trailing Vietnamese Time-of-Day Date Parsing (`extraction.py`):** Added `_TIME_SUFFIX_RE` so phrases like `thứ 5 13h00`, `thứ năm lúc 13h`, `29/11 17:00`, `T6 9h30 sáng`, and `2026-12-05 18:00` deterministically resolve to date-only `YYYY-MM-DD`, while ambiguous phrases such as `cuối tuần 17h` still emit clarification chips.

---

## [0.9.0] — 2026-12-03 (Pre-OSS Feature & Integration Closure)

- Per-person `.ics` calendar export (`GET /v1/calendar/ics?person_id=...`) and read-only HR pending-review queue on `/nhan-su`.
- Public no-login team trial & showcase workspaces with join codes and personal return codes.
- Stage 3 SSE realtime stream (`/v1/events/stream`), workspace analytics (`/v1/analytics`), execution risk/follow-up coordination drafts, 1-click clarification chips, and consented Zalo/Messenger screenshot OCR (`/v1/capture/ocr`).
- Stage 2 bilingual Vi–En hybrid RRF retrieval (BM25 + 21 concept clusters + char 3-grams + optional dense embeddings), line-aligned transcript chunking up to 80,000 chars, grounded decision checks, and 120-event Vietnamese benchmark (`88.89%` duplicate avoidance vs `47.22%` stateless LLM).
- Shared canonical connectors for Slack (Events/Socket Mode/Commands/Interactive Actions), Trello (idempotent outbox + Done-list pull), Google Calendar OAuth sync, Discord bot, and Telegram bot.
