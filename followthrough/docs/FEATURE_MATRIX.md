# FOLLOWTHROUGH capability truth table — 2026-12-09

| Capability | Actual status | Evidence / notes |
|---|---|---|
| Canonical PostgreSQL tasks, optimistic versions & audit history | **Verified** | Migrations `0001`–`0006`, `expected_version` 409 conflict checks, atomic `TaskEvent` + `Outbox`, tenant isolation tests |
| Vietnamese Next.js Hub, Kanban, Today, Decisions, Calendar, HR queue | **Verified** | Production `next build` (17 routes), `tsc --noEmit`, desktop & mobile Playwright E2E suite |
| Keyless local OSS AI (`compose.oss.yaml`: Ollama + `faster-whisper`) | **Implemented & unit/build verified** | Keyless local URL allowance + zero-Auth headers tested with `MockTransport`; `asr` image builds; live Ollama pull depends on local model download |
| LLM failover (`LLM_FALLBACK_*`) | **Unit verified** | Bounded failover on primary timeout/`5xx` in `extraction.py` and `assistant.py` |
| Hybrid Vi–En retrieval & chunked extraction | **Verified + benchmarked** | 21 concept clusters, char 3-grams, BM25, optional dense embeddings, 80,000-char chunking; 120-event live benchmark (`88.89%` duplicate avoidance vs `47.22%` stateless LLM) |
| Vietnamese date & trailing-time resolution | **Verified** | Deterministic anchored `resolve_date()` handles prefixes & trailing times (`thứ 5 13h00`, `29/11 17:00`); ambiguous terms (`cuối tuần`) produce clarification chips |
| Grounded workspace Q&A assistant & Vision OCR | **Implemented & verified** | Scoped retrieval + citation validation; consented PNG/JPG/WebP OCR (`ingested=false`) |
| Local CPU `faster-whisper` ASR (`followthrough/asr/`) | **Verified** | Bounded CPU `int8` worker, unit tests (`5 passed`), Docker image build verified; live Vietnamese audio accuracy depends on chosen model (`tiny`/`base`/`small`) |
| SSE realtime stream, analytics & project handover | **Verified** | `/v1/events/stream`, `/v1/analytics`, `/v1/calendar/ics` (per-person), `/v1/projects/{id}/handover(.md)` |
| Slack adapter (Events, Socket Mode, Shortcuts, Commands, Actions) | **Verified** | HMAC raw-body check, 5-min replay bound, fast-ack durable queue, 76 connector tests + live showcase run recorded `2026-12-03` |
| Trello sync & Done-list completion pull | **Verified** | Canonical `[FOLLOWTHROUGH:<uuid>]` marker, reconciliation, outbox worker + live showcase sync recorded `2026-12-03` |
| Google Calendar OAuth, Discord bot, Telegram bot | **Implemented, opt-in** | Adapters, routes, and unit tests implemented; live OAuth/bot tokens require operator credentials and consent |
| Exact sample replay (`DEMO_FIXTURE`) | **Simulated demo only** | Explicitly labeled `DEMO_FIXTURE` in isolated demo workspaces; arbitrary custom text never fakes AI |
