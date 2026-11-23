# BEFORE project state

Updated: 2026-11-23, Asia/Ho_Chi_Minh. Owner: lead.

## Goal / milestones
- G0 complete: full 796-line master specification read; workspace and Git checked; created isolated `momebeo` Git repository without modifying other user work.
- G1 complete locally: production Docker backend/frontend reachable at loopback8000/3000. High/benign/ambiguous demo API smoke and24desktop/mobile browser tests pass through same-origin production proxy.
- G2–G4 local implementation/tests complete with documented limitations: rules-only temporal timeline, live-provider adapter tested with fake transport only, longer ambiguous-case abstention weak. G5 deploy artifacts and local production runtime verified; public deployment and live AI NOT verified.

## Environment actually observed
Node 26.13.0, npm 12.2.2, pnpm 12.17.0, uv 0.13.7, Docker 29.9.3 daemon accessible. Python 3.12.14 available via uv (system Python 3.14). 16GiB RAM. Agent Teams/tools available; lead model cx/gpt-6.1-sol. Broad local filesystem access; no approval prompts permitted. No configured LLM_BASE_URL/LLM_API_KEY/LLM_MODEL/OPENAI_API_KEY. No tesseract or browser binary on PATH. ffmpeg present.

## Verified commands
- Workspace pwd/ls, git status (parent workspace not a repository; expected, resolved by creating separate project).
- Runtime version checks, Docker info, uv python list, environment key presence only (no secrets printed).
- git init momebeo succeeded; branch not yet committed.

## Boundaries and blockers
- No external publication, deployment, spending, payment endpoints, or credentials discovery authorized.
- Live model needs user-supplied provider settings; limited rules mode must be explicit.
- OCR initially manual-correction fallback until local OCR installation is verified.
- Contest rules have not been independently verified; brief treated as supplied requirements, not external fact.

## Milestone: supporting implementation persisted
- Agent Teams confirmed: backend-engineer owns backend/, frontend-engineer owns frontend/. Both tasks claimed and running; lead owns root/data/scripts/docs/evaluation/submission.
- Frontend source now includes all required routes and React-memory state/API client; code review began (no test claims yet). Backend implementation pending teammate completion.
- Four explicitly synthetic demos authored. 72 synthetic cases generated across 18 template families, 48 development / 24 family-held-out; dataset fixed before evaluation.
- Real evaluation runner, HTTP smoke, two-process local startup, safe allowlisted packager, Makefile, compose config and CI authored.
- ReportLab/pypdf isolated release tool environment installed. Generated and validated real one-page A4 guide (595.28×841.89pt) and ten-slide pitch draft; both explicitly mark absent public deployment/live model. Video storyboard only, no fabricated recording.
- `docker compose config --quiet`, Python script syntax checks and PDF page-count/dimension checks passed. No actual app test/build/benchmark yet.

## Resumed 2026-11-23 13:21–13:26 +07 milestone
- Human requested continuation; goal resumed. No old managed jobs or service ports survived; local API restarted by lead (RATE_LIMIT_PER_MINUTE=120 for tests, production default30) and frontend by owner.
- Backend now persisted core/providers/QR/images. API actual job HIGH and family LOW pass after negation/decimal/currency fixes. Rental demo incorrectly LOW; regression owned by backend engineer. No tests falsely counted as green.
- Full first browser run:16 passed/4 failed (2 ambiguous verdict failures,2 duplicate text locator failures being corrected); static+mock isolation earlier8 passed. These are not live-model tests.
- Initial rules-only evaluation actually run on72 synthetic cases,136/136 exact grounded quote items; heldout high-concern detection had8TP/0FP/0FN/16TN BUT ambiguous abstention0%. Preserved evaluation/results_initial.json and metrics_initial.md before fixes. Subsequent rerun is iterative and no longer blind; do not claim independent validation.
- Corrected gitleaks config source scan passed0 findings (excluded dependency/build trees). Initial13 generated Next signing/encryption-key matches investigated, not provider secrets.
- Packaging strengthened to explicit reviewed manifest, approved synthetic data/binary files only, fail-closed scanner and exact scanned staging bytes. Manifest/package pending final review.

## Final local verification milestone
- Both owned tasks completed; lead `make test` passed78backend tests,9release-guard tests,ruff and frontend typecheck. One Starlette testclient deprecation warning, no failed/skipped tests.
- Hardened image processing uses isolated native subprocesses with CPU8sec/memory512MiB/wall10sec limits, kill/reap cleanup and bounded output; OCR deadline6sec. Multipart RAM spool26MiB, early max5files/1field, QR1file/0fields; exact body bounds and safe Starlette exceptions.
- Actual Docker backend initially failed nonroot0600 ownership; fixed, rebuilt finald70504c256a3. Frontend final7d2b773506ec. Both local containers started with `docker compose up -d --wait`; backend healthy, frontend serves3000. Ports bind127.0.0.1 only. No public deployment.
- Lead actual proxy smoke passed high/benign/ambiguous/consent/QR. Lead production container Playwright24/24passed, separate from earlier owner run24/24. Actual Tesseract CPU OCR on synthetic printed text passed nonroot/networknone; vie/eng/osd installed. Not real Vietnamese OCR quality proof.
- Measured iterative rules benchmark72cases:20TP/0FP/4FN/48TN high concern;132/132exact-grounded quotes; ambiguous abstention16.7% overall/0%heldout remains known weakness. Initial artifacts preserved and iterative exposure disclosed.
- Updated one-page A4 guide/10slide pitch with actual screenshot and measured weakness; public URL/contact/live AI pending, storyboard is not a video.

## Running services
`docker compose ps` shows momebeo-backend-1 and momebeo-frontend-1; local product http://127.0.0.1:3000, API http://127.0.0.1:8000. Docker manages these after command exits; `docker compose down` stops product, not DSH GUI. No unmanaged replacement DSH server.

## Last-minute dependency audit correction
Exact installed-env pip-audit found42known Pillow12.3.0 vulnerabilities (all patched13.0.0). Existing cap<13prevented fixed dependency. Targeted task-3 upgraded Pillow13.0.0+lock;78tests pass, exact-environment reaudit0known vulnerabilities across29published packages (local project skipped, no suppressions). Patched container265491104a9a rebuilt/recreated healthy; proxy smoke, network-disabled actual OCR and24/24production browser rerun pass. Initial audit retained in artifacts/backend-dependency-audit.json; distributable summary evaluation/dependency_audit.json. Final archive regenerated with patched lock.

## Continuation round1 — API/documentation release readiness
Actual running OpenAPI lacked multipart requestBody for manually bounded upload routes. Added explicit OCR5-file/consent and QRsingle-file OpenAPI schemas without changing runtime parser limits; two regression tests added, backend now80passed/1deprecation warning andruff clean. Added scripts/check_live_ai.py: default configuration-only preflight verified configured=false/live_requests=NOT_RUN; only explicit owner --allow-live can send synthetic fixtures to provider. No external call made. Local archive now96reviewed files after these additions; regenerated and runtime OpenAPI checked after rebuild.

## Continuation round2 — live acceptance authorization regressions
Added four explicit no-network test-double regressions for scripts/check_live_ai.py: configured-but-no-opt-in sends zero model calls; explicit-opt-in without config sends zero calls/exits2; fallback never counts as live success; expected bands pass only in the deliberately mocked live branch. Actual backend84passed/1dependency warning,ruff clean. No runtime app code changed this round; existing production Docker remains same verified build. Source archive97reviewed files after test addition and regenerated secret scan. Live credentials and public deployment authorization still absent; no external actions attempted.

## Continuation round3 — external completion prerequisite confirmed
Rechecked clean Git, healthy Docker backend and reachable production readiness. Both actual API readiness and configuration-only preflight still report llm_configured=false/RULE_ONLY_FALLBACK; no live request sent. The same missing owner-supplied LLM settings and missing explicit authorization/account for public deployment persisted across continuation rounds1,2,3. Local implementation/release checks are complete to the verified scope; optional extra local polish cannot establish a live provider or judge-accessible public URL. Goal is blocked on those external prerequisites, not marked complete. No credentials searched outside project configuration and no public publication attempted.

## Next runnable task
Pillow13security remediation and full production regression complete. Final archive regenerated after documentation updates. Local source packaging complete: scripts/release_files.json lists94explicitly reviewed files, scanner fail-closed0findings over exact staged bytes, ZIP integrity passed; regenerated after final docs. Local checkpoint commit follows final diff review. Next highest-value external action: owner configures real LLM_BASE_URL/LLM_MODEL/LLM_API_KEY securely and authorizes selected public cloud deployment. Re-test live inference/public URL before contest-ready claim. Do not tune from exposed heldout data or imply known ambiguity weakness is solved.
