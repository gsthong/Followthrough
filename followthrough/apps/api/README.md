# FOLLOWTHROUGH API / durable worker

Python3.12, FastAPI, Pydantic2, SQLAlchemy2, psycopg3. Production persistence requires PostgreSQL; SQLite is only isolated unit testing. No old BEFORE pipeline is imported.

## Run

From this directory:

```sh
uv sync --frozen --python 3.12
export DATABASE_URL=postgresql+psycopg://followthrough:localdev@127.0.0.1:5544/followthrough
uv run python -m app.migrate
uv run uvicorn app.main:app --host 127.0.0.1 --port 8100 --no-access-log --no-proxy-headers
# Separate shell/process, same database/config:
uv run python -m app.worker
```

Migrations are explicit, versioned and advisory-locked on PostgreSQL. Initial schema plus integration additions never drop existing data. API import/startup does not silently mutate schema. Docker build context is repository root; connector dependency/copy wiring belongs to final integration step.

Settings load `followthrough/.env`: DATABASE_URL, APP_SECRET, SESSION_TTL_HOURS24, LLM_BASE_URL, LLM_API_KEY, LLM_MODEL, LLM_TIMEOUT_SECONDS30(max30), CORS_ORIGINS, FIXTURES_PATH(default followthrough/fixtures/scenarios.json), WORKER_POLL_SECONDS1, JOB_MAX_ATTEMPTS3, RATE_LIMIT_PER_MINUTE60. APP_SECRET is not a substitute for tenant sessions. Server-only credentials never appear in API projections.

## Behavior / boundaries

- POST `/v1/sessions/demo` creates a fresh synthetic workspace, Bảo(admin), An, Tuấn, one project, three distinct manual sample tasks, and a cryptographically random session token. Only SHA256 hash is stored; expiry24hours. Frontend proxy consumes token into HttpOnly cookie; no token in browser JS storage. Public demo creation capped10/IP/minute.
- All private `/v1` data requires membership from opaque bearer session. Project/owner/target/evidence/proposal/job scopes are explicitly checked. Similarity retrieval filters workspace+project before lexical ranking; no cross-tenant title matching. Foreign keys plus domain scope checks enforce relationships; not every tenant relation uses composite SQL foreign keys.
- Manual CRUD, optimistic version CAS, history, compensating undo and durable outbox work without LLM. Accepted human corrections lock fields; subsequent automation cannot overwrite them. Late source time does not silently supersede newer confirmed state. A stale version returns409.
- Custom input without explicit configured LLM returns503 AI_UNAVAILABLE, never a heuristic or fixture success. Fixture mode requires synthetic workspace AND exact controlled scenario text. DEMO_FIXTURE is returned throughout job/proposal/source provenance. Expected fixture outputs are not live inference or accuracy evidence.
- Ingest returns durable job ID immediately. Immutable source text includes event time/timezone, actor, provider identity, revision and SHA256 digest. Unique delivery and object/revision identities prevent duplicate ingestion. Repeated delivery content mismatch returns409. Consent required. Source20,000chars, HTTP128KiB; per-workspace60sources/minute and10activejobs, enforced transactionally under workspace lock. Model shortlist20tasks (from200recent scoped tasks), max20items,5quotes/item,5000outputtokens,128KiBresponse, bounded2attempts and30second extraction deadline.
- Worker PostgreSQL SKIP LOCKED lease claims include fencing tokens. Extractions occur outside write transaction; project lock serializes canonical match/mutation. Mutations plus history+evidence+outbox+job success commit together. Transient failures retry with exponential delay max3attempts; exhausted/stale jobs become visible failed state. Separate worker must run for progress; API readiness does not falsely claim worker heartbeat/live-provider connectivity.
- Quotes must match exact stored source ID and Python Unicode codepoint offsets. Invalid evidence is ignored, never used. Model target IDs/owners must be supplied scoped candidates. Raw deadline must appear in source and is deterministically resolved against source timezone/date. Supported exact dates/mai/hôm nay; ambiguous cuối tuần stays unresolved. No invented due clock time.
- Balanced/proactive only auto-accept explicit eligible CREATE/PATCH/LINK with verified admin/current owner authority and no uncertainties. Observe reviews all. COMPLETE/CANCEL always review; disguising done/cancelled inside PATCH cannot bypass this. LINK_EVIDENCE cannot mutate fields. Exact repeated title alone prompts clarification to avoid collapsing recurring instances. Dependency DAG rejects self/cycles/cross-project references; unknown prerequisite person is not invented as a task.
- Unsupported ambiguity/clarification is kept pending; currently no full conversational clarification editor endpoint. ASK_CLARIFICATION cannot be accepted into an invented task. User may reject or manually create confirmed task. Decision API only exposes persisted grounded decisions; raw model decision strings are not committed without dedicated quote validation, so extraction may leave decision list empty.
- No private source URLs fetched, no raw input/provider errors logged, error bodies omit validation input. Data is intentionally persisted in PostgreSQL, not stateless. Demo reset clears own tasks/proposals/sources/jobs while keeping current session. No public deployment, live model, Slack or Trello verification is claimed without actual external credentials and measured test.

## Tests actually run before integration handoff

```sh
TEST_DATABASE_URL=postgresql+psycopg://followthrough:localdev@127.0.0.1:5544/followthrough uv run pytest -q
uv run ruff check app tests
```

2026-11-26 backend handoff:35passed,1Starlette/httpx deprecation warning,4.74seconds. Includes3real PostgreSQL concurrency/persistence tests,4lead-auth/integration negative tests,28SQLite/pure/mocked-provider tests. No live LLM calls. Scoped backend Ruff passed; lead-owned integration modules require final combined lint. Initial migrations actually applied to PostgreSQL16 at127.0.0.1:5544. Without TEST_DATABASE_URL,3real-DB tests skip explicitly; do not report them as passed.

Real-DB tests create isolated random workspaces, do not drop schema; stop production/local worker while running queue claim tests to avoid consuming shared jobs. Lead owns final connector wiring, API/worker restarts, Docker runtime verification and browser integration after handoff.
