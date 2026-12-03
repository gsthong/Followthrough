# Observed FOLLOWTHROUGH web verification

Date: 2026-11-26, Asia/Ho_Chi_Minh. Scope only `followthrough/apps/web`. Real local backend port8100, real Postgres and worker started/owned by lead. Frontend production port3100; no legacy3000/8000 modification. No public deployment or real external provider calls made by frontend task.

## Commands observed

- `npm install --no-audit --no-fund`: exit0, 31 packages installed.
- `npm run typecheck`: exit0, including after final browser suite.
- `NEXT_TELEMETRY_DISABLED=1 npm run build`: exit0, Next16.4.6, all11 outputs (9 product surfaces including capture, localized404, authenticated API proxy).
- `npm audit`: **found0 vulnerabilities**.
- First manual browser test exposed a transient optional-route404 while backend thin slice was not yet complete. Temporary404 fallback was removed once full backend routes existed; final UI does not silently substitute empty data for API failure.
- Manual real-browser follow-up: **2/2 passed** desktop/mobile,10.5s.
- Initial broader8test run: **6passed2failed**, failures were real demo-session quota429 after >10 sessions/min across parallel team smoke attempts. App showed actual controlled limit error. Backend added configurable local test quota while production default10 remains; no fake success response.
- Final `PLAYWRIGHT_BASE_URL=http://127.0.0.1:3100 npm run test:e2e && npm run typecheck`: **10/10 passed**, exit0. One worker,5tests desktop1440×1000 and5tests mobile360×800. Local demo quota60 supplied by lead for repeatable test workload.

## Actual final coverage

Every browser request used actual Next proxy, FastAPI, real Postgres and durable worker. No Playwright route-fulfill mocks were used. AI operations intentionally use backend's exact published DEMO_FIXTURE scenarios; this verifies transport/state/domain behavior, **not live model quality**, Slack/Trello sync or ASR.

1. Isolated demo session: token omitted from JSON, HttpOnly/SameSiteLax cookie, no token in document.cookie; Secure cookie works on Chromium127.0.0.1. Manual create/complete/undo retains canonical ID and audit history. No private localStorage/sessionStorage writes.
2. All5 lifecycle steps under observe policy: create, date patch28→29November, LINK_EVIDENCE, blocked patch, reviewed complete. Same canonical task UUID, exactly one matching task, ≥5 evidence/history entries. Undo returns completed task to blocked without deleting history.
3. Custom arbitrary text without configured AI returns honest failure. Consent needed before send. Editing a fixture removes fixture-mode indicator and switches to custom processing, never substitutes fixture outputs.
4. Ambiguous proposal rejected through UI. Real stale expected version yields409. Second isolated browser workspace cannot retrieve first workspace task (404).
5. All9product routes render without horizontal overflow at360px; honest disconnected integration/model states; foreignOrigin mutation rejected403; mobile navigation works and keyboard focus visible.

## Persisted delivery

- Runtime server-only `BACKEND_URL` proxy, exact-origin unsafe-method checks, bounded128KiB request bodies, no-store responses, no browser-supplied Authorization forwarded.
- Productivity UI visually distinct from legacy BEFORE; canonical board/list/date view, task drawer source/diffs/history/undo, Inbox accept/edit/reject, capture text/transcript file review, bounded job polling and retry, honest status pages.
- Manual edit PATCH includes only changed fields to avoid locking unrelated fields.
- Standalone Dockerfile uses apps/web local build context, non-root node user, runtime port3100 and runtime backend URL. Lead owns actual image/container verification and integration.

## Actual screenshots

`artifacts/welcome-desktop.png`, `artifacts/today-desktop.png`, `artifacts/task-mobile.png` were captured from real production browser sessions and visually inspected. Artifacts/reports are excluded from Docker context. Mobile task screenshot is a viewport/full-page capture while drawer is open; drawer itself scrolls vertically, no horizontal overflow.

## Boundaries

No live AI credentials/inference, Slack install/event, Trello create/update, ASR or public hosting claim. Meeting UI supports selected transcript text only; no fake recorder or fetched transcript. Projects are current seeded scope; creation API not wired in this frontend. Accessibility checks cover keyboard focus, drawer keyboard trap/Escape, labels and mobile overflow, not full independent WCAG audit. Data persists server-side as documented; logout is not global data erasure. No root/legacy edits. Managed frontend process stopped and collected for lead Compose cutover; no unmanaged process started.

## Targeted existing-session import follow-up (task7)

Added `/api/session/import` and **Mở không gian riêng** for an already-issued workspace bearer, not an operator secret. Server validates GET `/v1/session`, accepts only bounded token format/body4KiB, exact Origin and15s timeout, then sets HttpOnly/Secure-production/SameSiteLax cookie. No token in returned JSON, browser persistence, URLs or logs. Password field clears immediately before awaiting response. Private sessions display authenticated-private labels, hide demo reset and controlled fixture panel; actual bootstrap remains backend operator action.

Final `NEXT_TELEMETRY_DISABLED=1 npm run build && npm run test:e2e && npm run typecheck`: **12/12 passed**, exit0, including original10 regression checks plus2 desktop/mobile actual API session-import tests. Import tests obtain a valid synthetic session bearer only in test-process memory, verify invalid bearer401, valid200, token omitted, input cleared, HttpOnly/Secure and cross-origin403. No Playwright mocks. This verifies real session authentication transport, not a newly provisioned private operator workspace; lead owns separate actual-private bootstrap acceptance. Playwright-managed production server cleaned after run; no frontend service left running. Source frozen after results/docs, lead must rebuild latest Docker source.

## Docker verification — 2026-11-27

Verification-only against user-committed checkout `c3def50`; no application source edits or duplicate web/API startup. Existing Compose frontend3100, API8100, Postgres and workers owned by lead.

- `npm run typecheck && npm audit`: exit0; **found0 vulnerabilities**. No redundant local build: production artifact already supplied by Docker.
- `curl --fail --silent --show-error --max-time 10 http://127.0.0.1:8100/ready`: HTTP200, database:true, llm_configured:false, model_status:UNAVAILABLE. Worker field `separate_process_required` is configuration wording, not by itself worker-liveness evidence.
- `PLAYWRIGHT_BASE_URL=http://127.0.0.1:3100 npm run test:e2e`: **12passed (1.4m)**, exit0,6desktop+6mobile against actual Docker production frontend. Explicit base URL disables Playwright web-server startup. Lead temporarily set local demo quota60; production default10 unchanged.
- All five canonical fixture lifecycle steps, ≥5 source/history entries, review/undo, manual CRUD, invalid/custom-AI handling,409stale/404tenant/403origin, cookie import and360px responsiveness passed. No route mocks; fixture AI is labeled DEMO_FIXTURE, not live inference.
- Actual `artifacts/welcome-desktop.png`, `artifacts/today-desktop.png`, `artifacts/task-mobile.png` refreshed by this run. Today desktop visually inspected with27November date. Screenshots contain only synthetic test content.

True private operator-provisioned workspace browser verification remains a separate lead-provided fixture/acceptance step; existing12 import tests use a valid synthetic bearer and must not be relabeled as private provisioning. No external AI/Slack/Trello/ASR calls, public hosting or provider credential claims. Docker services left running untouched; only test job started and collected.

## Grounded assistant UI — 2026-11-27 product phase2

Added `/assistant` and navigation entry, using POST `/v1/assistant/ask` with explicit question/context provider consent and optional selected project. Four prompt starters cover today's priorities, blockers, deadline reasons and report drafts. Answers render as plain text, retain unknowns and open canonical TaskDetail from citation buttons. UI states answer/draft does not create, complete or send anything. Actual model unavailability remains an error; no fixture substitute. Question/result state and request version clear on reset, workspace change and unmount; cancellation ignores stale responses.

- `npm run typecheck && NEXT_TELEMETRY_DISABLED=1 npm run build`: exit0, `/assistant` compiled.
- Managed spare frontend3110 used solely for simulations; Docker3100 left untouched.
- `PLAYWRIGHT_BASE_URL=http://127.0.0.1:3110 npx playwright test tests/assistant.spec.ts && npm run typecheck`: **6/6 passed**, exit0 (3desktop+3mobile). Every API response in this test file deliberately intercepted; tests named **SIMULATED**, not live model evidence. Cases cover consent prevents requests, citations open drawer, unknowns/draft disclaimer,503 recovery,360px overflow, cancellation and reset ignoring stale responses.
- No actual model call made by frontend owner; awaiting lead live-gate/API wiring permission. Backend schema inspected and matches question2000chars/project/citations/unknowns/LIVE_AI contract. Spare3110 process killed and collected after tests; no additional process left running. Source ready for lead web-image rebuild, actual live assistant verification remains pending.

## Audio capture UI — 2026-11-27 product phase2

Added capability-gated audio panel in capture meeting mode. GET `/v1/audio/status` must confirm configured ASR before upload/mic enable. Separate recording-rights and external processing consent. Native MediaRecorder opens mic only after explicit user click, shows recording indicator/stop, bounds5minutes/15MiB, stops media tracks on stop/error/reset/unmount and invalidates late responses. Audio remains in memory; no fake meeting bot or assumed remote-speaker capture. Upload result requires LIVE_ASR+ingested:false, inserts editable transcript and resets ingestion consent; no automatic source/task creation.

Proxy body limit remains128KiB except exact `/v1/meetings/audio`16MiB bounded multipart envelope. Audio proxy100s/client105s; assistant-only proxy85s/client90s as coordinated with lead; other request bounds unchanged50s/55s. No broad timeout or upload bypass.

- `PLAYWRIGHT_BASE_URL=http://127.0.0.1:3110 npx playwright test tests/audio.spec.ts && npm run typecheck`: **4/4 passed (8.9s)**, exit0. Two explicit **SIMULATED** paths on desktop/mobile: unavailable ASR disables audio with editable text alternative; configured upload requires both consents and returns editable transcript without ingest. All API responses intercepted, synthetic byte payload only, no actual mic or ASR/provider call.
- Final `npm run typecheck && NEXT_TELEMETRY_DISABLED=1 npm run build` after targeted assistant timeouts: exit0, all routes compiled.
- Spare3110 process stopped/collected. Docker3100 unchanged, latest image rebuild belongs to lead. Real audio transcription and physical microphone recording remain unverified, not counted as live ASR evidence.

## Release regression — 2026-11-30 (completed)

Scope tests and this report only; no frontend application changes by test owner. `npm run typecheck && npm audit` exit0, audit found0 vulnerabilities. Enumerated46 browser cases:23desktop+23mobile; FT_LIVE_TESTS explicitly unset, so2real-model opt-in cases must skip. Default tests use isolated synthetic workspaces/manual tasks/exact DEMO_FIXTURE or explicitly SIMULATED transport fixtures, not new provider inference.

Initial full Docker run:37passed,7failed,2skipped. Failures:2old assertions assumed AI configuration UNAVAILABLE while server was configured;4graph simulation fixtures used free-text reason not current reason enum/localized contract;1desktop five-step fixture job exceeded45s during possible concurrent lead Postgres/worker maintenance. Root cause of that timeout not proven. Focused follow-up: mobile fixture passed17s; desktop exceeded overall60s test budget after multiple successful steps. Increased only that five-step test's overall budget120s, preserving per-job success assertion/45s timeout; tightened combobox and Inbox-ready selectors. No product success expectation relaxed.

Second full run was explicitly cancelled at lead request during API/worker rebuild; it is not a completed release result. It showed desktop fixture success20.4s and exposed a genuine integration UI defect: new Telegram/Discord providers rendered with fallback title Trello. Lead applied one-line actual-provider label map; tests now require one card per provider and exact correct heading plus backend message/status. Do not mask this as selector-only failure. API-truth assertions and graph mocks were updated to current schemas. After lead supplied stable Docker web `3eebef2b697e` and API `8a13`, final command `env -u FT_LIVE_TESTS PLAYWRIGHT_BASE_URL=http://127.0.0.1:3100 npm run test:e2e && npm run typecheck` returned **exit0:44passed,2skipped (1.9m)**. All46 enumerated cases completed. Desktop22passed+1skip, mobile22passed+1skip. Five-step fixture tests passed16.6s desktop/17.0s mobile with per-job success expectations unchanged.

Final coverage split:20wholly simulated transport/UI cases (assistant6, audio4, collaboration Unicode/WebSpeech4, workflow graph4, onboarding quota2), plus24actual product/API-backed cases (collaboration6, hub10, onboarding4, session import2, real workflow2). Two hub custom-provider recovery cases within that24 also deliberately intercept503; their remaining session/capture UI is actual. Exact fixture task lifecycle uses real API/Postgres/worker but fixed DEMO_FIXTURE, not live LLM. Two real-model opt-in tests intentionally skipped; no new LLM, ASR, Slack, Trello or Discord live-provider request was made by this default suite. The counts must not be reported as44 live-AI tests.

Actual screenshots refreshed from final Docker run: `artifacts/welcome-desktop.png`, `artifacts/today-desktop.png`, `artifacts/task-mobile.png`, `artifacts/workflow-actual-desktop.png`. Playwright HTML report in `playwright-report/index.html`; generated reports/screenshots not public deployment proof. No duplicate server started and no Docker service modified by test owner. Every relevant test job collected; no running test process remains. Application source stayed frozen during final run. Only tests `hub.spec.ts`, `workflow-graph.spec.ts` and this report changed in release-verification scope; lead separately fixed actual provider heading bug and deployed image before final run.

## Integrated PR landing/HR review — 2026-11-30 evening

Reviewed actual `/gioi-thieu`, `/nhan-su`, HR sample/workspace adapters and shell. Public marketing correctly bypasses private workspace chrome; public HR defaults to explicitly fictional6-person/15-task sample, disables current-workspace data without a session, and performs no salary/performance ranking or invented real employee claims. Root `/` still serves workspace welcome/control-center; marketing is explicitly `/gioi-thieu`, not silently made the default entry point.

Concrete findings approved for minimal fixes: workspace HR adapter incorrectly marked synthetic demo workspace data as real; HR load dependencies omitted workspace/person identity and could retain old tenant data during a same-tab session switch; landing privacy copy used absolute isolation/no-external-processing language. Fixed only approved `app/nhan-su/page.tsx`, `lib/hr/workspace-source.ts`, and copy in `app/gioi-thieu/page.tsx`. Adapter now reads authenticated session synthetic flag; demo data gets explicit fictional-workspace label. HR scope key includes source/workspace/person/generation, old render hidden immediately, pending loads abort/version-check on scope change. Truncation note accurately refers to API-returned tasks, not unbounded all-workspace totals. Marketing copy scopes authorization and separate AI/audio consent instead of absolute claims.

Preserved original two integrated `landing-hr.spec.ts` tests and all baseline assertions from Git HEAD after noticing file preexisted; added public no-mutation/session creation check and explicit SIMULATED tenant-change/sample-label regression. No secrets/model/provider calls, no new dependencies. `npm run typecheck && NEXT_TELEMETRY_DISABLED=1 npm run build && npm audit` and final post-fix typecheck/build returned exit0; audit0 vulnerabilities.

Actual targeted browser run: `PLAYWRIGHT_BASE_URL=http://127.0.0.1:3110 npx playwright test tests/landing-hr.spec.ts` **8/8passed (18.6s)**, desktop/mobile. Six cases are explicitly SIMULATED API/no-session/identity transport, two public rendering cases use actual local UI/API read requests and assert zero mutations; none establish live HR integration. No salary, performance or connector measurements added. Spare3110 managed process stopped/collected after run; Docker3100 and cloud services untouched. Latest integrated application source needs lead rebuild/deploy; this result is not a cloud-deployment claim.

## Final integrated regression — 2026-11-30 22:10 Asia/Ho_Chi_Minh

After lead confirmed stable integrated Docker API `e200` and web `1023`, ran `env -u FT_LIVE_TESTS PLAYWRIGHT_BASE_URL=http://127.0.0.1:3100 npm run test:e2e`. **Final exit0:52passed,2skipped,0failed,54total (2.4m)** across10files, desktop1440/mobile360. Each viewport26passed+1intentional live-assistant skip. No application/test changes during this final run; report-only handoff. Previous standalone landingHR8 checks are included in these52 passes, not additional tests to sum twice.

Coverage split:26wholly SIMULATED cases (previous20 plus landing/HR6),26actual local product/API-backed cases (previous24 plus public landingHR read-only2). Two hub unavailable-provider recovery paths inside the latter26 deliberately intercept503 and are not live inference. Exact canonical lifecycle uses DEMO_FIXTURE through real API/Postgres/worker. No new live LLM/ASR or external messaging/connector calls; no salaries/performance measurements or live employee-data claims. Keys not inspected. Two skipped tests require FT_LIVE_TESTS=1 and explicit provider authorization, intentionally absent here.

All authentication/manualCRUD/undo, source history, review/409/tenant404, collaboration polling/colleague sessions, Unicode/WebSpeech consent/reset, onboarding navigation/quota recovery, date-only ICS, workflow dependency ready/block transitions, public landing and synthetic HR scope guards passed in one stable run. Fixture lifecycle19.8s desktop/17.7s mobile. No duplicate server launched, no Docker/API/worker restarts or source edits by frontend owner. Managed test job collected; no running frontend-owned job remains. Cloud deployment, real provider verification and final PR operations remain lead responsibilities; local test result alone is not public release proof.

## Submission-final redesigned UI review — 2026-12-03

Read actual revision `066d4f5` (PR11–14 integrated UI) and ran `npm run typecheck && NEXT_TELEMETRY_DISABLED=1 npm run build && npm audit`: exit0, Next16.4.6 compiled17route outputs, audit found0 vulnerabilities. No restyle or unrelated application edit. Public judge create/join/rejoin route code does not require administrator provisioning; private data remains cookie-authenticated. Rich task titles and quick controls are native buttons, with separate inline preview and full drawer. SSE Next proxy streams upstream response body with no buffering and aborts on request signal; event-driven refresh falls back to8s polling on stream error.

Approved P0 correction in the workspace provider: clear personal rejoin credentials after logout or identity changes. Recheck request version after refresh so stale entry results cannot publish a credential or toast. Legitimate newly issued codes remain available. An explicit simulated identity-switch regression verifies the behavior.

Initial spare3110 full run was cancelled after observed legacy tests sent hardcoded Origin3100 and correctly received403; those failures are test/config mismatch, not weakened same-origin security. Parameterized only hub test baseURL/Origin and normalized collaboration test Origin with `new URL(...).origin`; no app trust-boundary bypass. Both paid-model opt-ins (`FT_LIVE_TESTS` and newer `LIVE_AI_E2E`) explicitly removed before rerun.

Final command `env -u FT_LIVE_TESTS -u LIVE_AI_E2E PLAYWRIGHT_BASE_URL=http://127.0.0.1:3110 npm run test:e2e` returned **exit0:70passed,4skipped,0failed,74total (3.5m)** across14files. Desktop35passed+2skips; mobile35passed+2skips. API1968 owned by lead, rebuilt UI on one managed spare3110, no duplicate3100 or service restart. Actual judge workflow creates empty workspace, invites another member, imports/rejoins via personal code and keeps HttpOnly cookie; these passed without preissued admin token. Five-step grounded fixture lifecycle passed19.7s desktop/16.3s mobile. All executed command-center, rich-card preview/drawer, Unicode, consent, OCR transport simulation, HR scope and360px no-horizontal-overflow checks passed. Four skips are two live-model flows on each viewport, not untested successes.

Coverage split:40wholly SIMULATED transport/UI cases,30local UI/API-backed cases (including two deliberate unavailable-provider503 recovery intercepts). Exact fixture extraction is DEMO_FIXTURE through real API/DB/worker, not live LLM. No new model, ASR, Slack, Trello, Calendar or OCR provider call by frontend owner. Actual live multi-task meeting extraction proof is separate lead gate, not claimed from these mocks.

Actual synthetic desktop snapshot `artifacts/submission-final-ui-desktop.png` captured after final suite from redesigned UI and visually inspected; existing suite refreshed mobile task and workflow screenshots. Managed spare3110 stopped/collected after screenshot; all test jobs collected, no frontend-owned process remains. UI source frozen for lead deployment; this local result is not a claim that new UI is already deployed publicly. Provider/server operational changes after this run require separate smoke verification.
