# FOLLOWTHROUGH web

Vietnamese productivity hub, deliberately independent of the legacy BEFORE UI and pipeline. Next.js16.4.6/React19.3.1/TypeScript5.9.3. No external fonts, analytics or asset services; original CSS and small inline SVG icons.

## Start

```sh
npm ci
npm run typecheck
NEXT_TELEMETRY_DISABLED=1 npm run build
BACKEND_URL=http://127.0.0.1:8100 APP_BASE_URL=http://127.0.0.1:3100 npm run start
```

Already-issued private workspace sessions can enter through **Mở không gian riêng**. Paste only a workspace session bearer issued by the operator, never an operator secret or provider key. `/api/session/import` validates upstream `/v1/session` before setting HttpOnly cookie, strips token from JSON, enforces exact Origin/4KiB body/15s timeout; input clears immediately after submission. Private sessions hide demo reset/fixture controls and display private workspace labels. Operator provisioning remains a backend/runbook action; no secret entered into browser.

App port3100 intentionally avoids legacy3000; backend8100 avoids legacy8000. Browser `/api/*` is proxied to server-only `BACKEND_URL` at **runtime**, not baked into Next rewrites. Production standalone Dockerfile uses **apps/web as build context**, listens3100 and supports runtime `PORT`, `HOSTNAME`, `BACKEND_URL`, `APP_BASE_URL`.

The proxy consumes the demo-session token and sets HttpOnly/SameSite=Lax/Secure-production cookie `ft_session`; token never returned to JavaScript or stored in private browser persistence. Exact Origin validation rejects foreign-origin mutations. It does not forward browser Authorization headers, upstream cookies, or arbitrary external URLs. Requests/responses no-store; request bodies bounded128KiB. Production HTTPS `APP_BASE_URL` should match deployed frontend origin. Chromium127.0.0.1 local Secure-cookie behavior is verified in browser tests, not a reason to disable Secure in production.

## Surfaces

- Today: real workspace counts/brief and source-aware task drilldown.
- AI Inbox: review/create/update/source quote/diff/edit/reject, actual server result only.
- Tasks: canonical board, searchable list, date-only view, manual CRUD, complete/reopen, compensating undo, evidence and version history. Manual editing sends only changed fields to avoid locking unrelated task fields.
- Capture: text and transcript TXT/MD/VTT/SRT import with original editable review, explicit processing consent, source event time+actor. Async job polling bounded60tries; errors/retry visible.
- Exact controlled scenarios: user chooses a published step and runs it through actual API/worker. Visible DEMO_FIXTURE label. Editing text/metadata disables fixture mode; arbitrary input without configured LLM shows honest AI_UNAVAILABLE.
- Projects, Meetings, Decisions, Integrations, Settings: reflect API data/capabilities only. No fake OAuth/connect button, recording, ASR, Google Meet or external task success. Unsupported CRUD/calendar providers explicitly not claimed.

Data is durable in backend workspace; unlike legacy BEFORE, this product does not claim no server storage. No raw content in localStorage/sessionStorage/IndexedDB. Demo reset is explicitly confirmed and scoped to current isolated workspace; logout revokes token, not data deletion. Settings explain retention/provider boundaries.

## Test

Start real backend+worker+Postgres via root runbook, then:

```sh
npx playwright install chromium
npm run test:e2e
# reuse an explicitly managed frontend
PLAYWRIGHT_BASE_URL=http://127.0.0.1:3100 npm run test:e2e
```

Playwright runs desktop1440 and mobile360 sequentially, production-server startup/cleanup managed automatically unless explicit URL supplied. Browser calls use real local API/Postgres/worker. AI operation assertions use explicitly labeled exact DEMO_FIXTURE, **not live inference**, Slack or Trello verification. A local test server may raise demo-session creation quota using `DEMO_SESSIONS_PER_MINUTE`; production default remains bounded.

Generated actual browser screenshots in `artifacts/`, reports in `playwright-report/` and failures in `test-results/`; ignored from container build. Read latest observed outcomes in `TEST_RESULTS.md` when available. No public deploy or credentials used by this frontend task.
