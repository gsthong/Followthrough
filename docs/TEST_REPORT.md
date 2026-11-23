# BEFORE execution evidence

Updated 2026-11-23. Observed local commands only; no public deployment/live-model success claimed.

## Observed checks
| Check / command | Observed result | Scope / caveat |
|---|---|---|
| Full master specification read | 796/796 lines; copied SHA-25691ec92ed1f867e4e7bd426a9bb3bd9baece429d6a05b2572c024fd24427e4195 | No unrelated user project overwritten |
| Frontend `npm run typecheck`, `npm run build` | PASS | Next16.4.6, React19.3.1, TS5.9.3; latest production build repeated after privacy fixes |
| Frontend `npm audit` and `npm audit --omit=dev` | 0 findings | Registry audit does not prove all vulnerabilities absent |
| Backend exact installed-env pip-audit initial |42known vulnerabilities, all Pillow12.3.0 | Upgraded to13.0.0, removed initial cap<13. Exact environment reaudit exit0:29published deps0known vulnerabilities; local before-backend skipped as unpublished project.78tests pass again. No suppressions; patched image265491104a9a rebuilt/recreated healthy, proxy smoke+actual network-disabled OCR+24/24production browser rerun pass. Summary preserved in evaluation/dependency_audit.json. First audit CLI used unsupported --no-deps without -r; corrected to --path .venv site-packages, failure investigated not hidden |
| Frontend owner suite + lead `PLAYWRIGHT_BASE_URL=http://127.0.0.1:3000 npm run test:e2e` | **24/24 PASS on both runs** | Lead final run uses actual hardened Docker backend + production frontend, real Chromium desktop1440/mobile360; see frontend/TEST_RESULTS.md |
| Lead `make test` backend `uv run pytest -q` | **78 passed**,1 dependency deprecation warning | Final isolated image-worker/multipart hardening included;9 release tests,ruff and frontend tsc also pass |
| Backend owner ruff check/format + lead ruff check | PASS |18 files formatted; final source frozen for integration |
| `python3 scripts/smoke.py` | PASS against actual8000 API | Health/readiness, high/benign/ambiguous demos, exact source quote validation, consent denial, unknown QR fields |
| Real `/qr/decode` + `/payment-intent/check` HTTP | PASS | Decoded reserved example.invalid URL locally; unknown fields remain UNKNOWN; no fetch/payment |
| Real frontend routes HTTP GET | All5 required tested200 | no-store/nosniff response headers; transient500 proxy before API and connection refusal after test-owned Next stopped were observed and resolved by service startup, not hidden |
| `python3 -m unittest discover -s scripts -p 'test_*.py' -v` | **9/9 PASS** | Packaging manifest excludes unlisted private data; rejects dotenv/credentials/key extension/unreviewed data/symlink/traversal/duplicates |
| `uv run --directory backend python ../scripts/evaluate.py` | PASS,72 synthetic cases | Rules-only,132/132 exact grounded quotes; metrics below |
| Corrected source gitleaks scan | PASS,0 findings | Initial full-tree13 matches all generated Next build/signing keys, excluded from source/package; final archive scan still required |
| `docker compose config --quiet` | PASS | Configuration validity only |
| `docker compose build frontend` | PASS latest7d2b773506ec | Actual production runtime and24browser tests subsequently passed |
| `docker compose build backend` | PASS finald70504c256a3 | Initial runtime failed0600 permission; fixed COPY ownership, rebuilt, actual nonroot runtime now passes |
| `docker compose up -d --wait` + proxy smoke | PASS | Actual backend healthy, frontend serves3000, all3demo/consent/unknownQR through production rewrite pass |
| Hardened Docker CPU OCR with `--network none`, nonroot/cap-drop/tmpfs | PASS | Actual sanitize worker + Tesseract recognized synthetic “BEFORE kiem tra hoi thoai500000VND”; languages vie/eng/osd confirmed. Not Vietnamese OCR accuracy benchmark |
| Generated PDFs + pypdf page checks | PASS | One A4 guide595.28×841.89pt,10-slide draft pitch. Both explicitly pending public URL |

## Browser suite: real vs controlled
24 total = static2 + isolation6 + journeys16. Isolation6 deliberately mocks consent/race/reset responses. Journey suite uses actual API for demo, analysis, normalization, source highlighting, real uploaded QR decode/unknown intent, and real OCR endpoint/manual-edit analysis. Within journeys, OCR-unavailable2 and one429/error2 are controlled responses followed by real recovery. These are not external live LLM tests. Keyboard focus and360px overflow checks are not a full WCAG audit. Local OCR fallback does not establish Vietnamese OCR quality.

## Measured synthetic result — iterative, not independent validation
72 authored fictional conversations across18 correlated template families,48development/24family-held-out. Initial artifacts preserved as evaluation/results_initial.json and metrics_initial.md before principled fixes from development demos. Later results are openly iterative after aggregate test outcomes were observed.

Current all-case high-concern confusion:20TP/0FP/4FN/48TN; precision1.000, recall0.833, F10.909. Benign high-concern false-positive rate0.000. Ambiguous abstention only0.167 overall and0.000 in heldout: **important known weakness**, not hidden by perfect quote matching. Grounded quote exact match132/132; grounding measures source match, not correctness of interpretation. Local rule p50/p95 from generated artifact are not AI/network latency. B0 keyword baseline measured; B1 live LLM and live hybrid NOT RUN. No real-world accuracy/prevention/generalization guarantee.

## Failures found and fixed / under verification
- Actual job demo initially LOW: blanket negation treated secrecy and “không cần kinh nghiệm” as benign; decimal amount split and currency folding lost context. Fixed with precise patterns/source preservation and unit regression.
- Actual rental demo initially LOW: too-short threshold missed ambiguous context. Development-demo short-context abstention fixed; longer ambiguous fixture weakness remains disclosed.
- First browser20 run16pass4fail:2backend abstention,2duplicate locator. Subsequent24 run22pass2selector failures from icon accessible names; corrected selectors; final24green.
- Independent frontend review: normalize previously sent before consent; fixed explicit guard+transport field. QR pending intent could show stale MATCH; inputs locked and delayed-response regression passes.
- Independent backend review: synchronous native image processing, default multipart disk spooling/part counts and base Starlette errors require hardening; resolved with isolated CPU/memory/wall-deadline workers, kill/reap cleanup, bounded in-memory parsing and safe Starlette base exceptions. Final78tests include timeout/output/cancel cleanup, metadata stripping,2MiB multipart not rolled to disk, framework errors and genuine QR decode;24production browser tests pass.
- Initial backend Docker runtime PermissionError despite green build: fixed COPY ownership to UID10001; rebuilt nonroot runtime, CPU OCR, proxy smoke and production browser suite pass. Build and runtime evidence remain distinguished.

## Continuation round1 evidence
- Added multipart OpenAPI docs without relaxing manual parser limits. Two new unit regressions pass: total80backend tests/1dependency deprecation warning,ruff clean.
- Rebuilt backend6c485383b815, recreated healthy. Actual runtime OpenAPI now exposes OCR required files+consent and QR required file; production proxy smoke again passes.
- Added live-provider acceptance script with no-call default. Executed configuration-only mode: configured=false/live_requests=NOT_RUN. No provider requests or costs incurred; --allow-live reserved for explicit owner invocation/permission.
- Source manifest expanded to96reviewed files; archive regenerated with fail-closed scan.

## Continuation round2 evidence
Four no-network test-double regressions verify live smoke authorization and honest fallback failure (not live inference proof). Backend now84passed/1deprecation warning;ruff clean. No runtime app change. Source package97reviewed files after test addition, fail-closed secret scan repeated.

## Pending external / final checks
- Completed: final78backend+9release regressions, hardened container runtime, network-disabled actual CPU OCR and24production browser tests.
- Completed local source packaging:94explicitly reviewed files, fail-closed gitleaks scan of exact staged bytes0findings, ZIP integrity verified. Owner external-sharing review still required. Archive regenerated after final documentation updates.
- CI authored locally; no remote GitHub run because repository not published.
- Real live-provider calls: NOT RUN, owner must supply actual endpoint/model/key securely.
- Public deployment/external smoke: NOT RUN, owner authorization/account required.
- MP4 NOT RECORDED; actual storyboard only. Draft PDFs need owner contact/public verified URL before submission.

## Safety and deployment limitations
No bank/identity/reputation verification, payment execution, saved private history or official MoMo affiliation. CORS is not authorization. Per-process quotas need edge protection behind proxy/multiworker public deployment. No absence-of-signal safety guarantee, no guilt attribution. Vendor retention is separate from BEFORE reset. Host lacks Tesseract; Docker has actual verified local OCR and vie/eng language packs. Only the synthetic printed test was measured, not real Vietnamese screenshot OCR accuracy.
