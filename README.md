# BEFORE

**Nhận ra dấu hiệu lừa đảo trước khi chuyển tiền.**

Vietnamese-first, evidence-grounded conversation review before a sensitive action. Independent from MoMo, banks and wallets; no payments, no account-reputation lookup, no criminal attribution, no guarantee of safety.

## Current truth

The local frontend/backend MVP is implemented: production build/typecheck and 24 browser tests have passed; lead regression passed78 backend tests and9 release-guard tests after isolated upload-worker hardening. See `docs/PROJECT_STATE.md` and `docs/TEST_REPORT.md` for **observed** commands and final gate status. No public deployment or successful live LLM call is claimed. Without configured provider credentials the application explicitly reports **RULE_ONLY_FALLBACK**, not completed AI analysis. Draft submission PDFs carry that limitation.

## Stack

- Next.js App Router, React, TypeScript, responsive Vietnamese CSS; no mandatory login.
- FastAPI, Pydantic v2, httpx; pure evidence/risk domain and optional OpenAI-compatible provider adapter.
- Local CPU Tesseract OCR when available, editable manual fallback otherwise; Pillow image validation and zxing-cpp QR decoding.
- Stateless request processing, no database, no raw conversation history and no private browser persistent storage. Active results are held in React memory and lost after refresh/reset.
- pytest/ruff and Playwright; versioned authored synthetic fixtures and a measured evaluation runner.

## Quick start

Prerequisites: Node >=20.9, npm, uv, Python 3.12 (uv can install it). This project was initially inspected on Arch Linux with Node 26 and uv 0.13.7. Docker is optional.

```sh
make install
make dev
```

Open **http://127.0.0.1:3000**, distinct from the DSH GUI. API: http://127.0.0.1:8000; OpenAPI: http://127.0.0.1:8000/docs. `make dev` binds loopback only and shuts both services down on Ctrl-C.

1. Open **Ví dụ** and choose a clearly marked fictional conversation.
2. Inspect/edit text (or upload and reorder up to five PNG/JPEG/WebP screenshots, then correct OCR text).
3. Read processing disclosure, consent, and run actual analysis.
4. Follow exact source citations, risk/uncertainty, prefix timeline and safe independent-verification steps.
5. Reset clears active browser state; there is no saved server case history.

```sh
# Optional local Docker deployment, not a public deployment
cp .env.example .env
docker compose up --build -d
# After health passes:
BEFORE_BASE_URL=http://127.0.0.1:3000 python3 scripts/smoke.py
docker compose down
```

Docker backend installs Tesseract with Vietnamese/English traineddata. Host OCR requires those installed separately; app reports a manual-edit recovery if unavailable. It never fabricates extracted text.

## Live model configuration

Copy `.env.example` to `.env` and set **real** owner-supplied `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, provider label and appropriate CORS settings according to backend config. Do not commit dotenv or paste secrets into chat. No default model, provider price, free quota or external privacy guarantee is invented. Readiness checks configuration, not successful provider connectivity.

The provider is an evidence extractor with constrained JSON, bounded retry/timeout and exact source validation. It cannot call tools or follow chat instructions. A source-matching quote is necessary but not sufficient proof of interpretation. Provider failure is an honest limited fallback. Live contextual extraction and rules-only prefix timeline are different capabilities; the timeline does not leak full-dialogue model evidence into earlier turns.

Provider processing has its own retention/training policy. Review that policy before public operation and update actual provider disclosure. Reset at BEFORE does not erase vendor records. No screenshots go to an external OCR provider in this implementation.

## API

See `docs/API_CONTRACT.md` for full shapes. Prefix `/api/v1`:

| Endpoint | Purpose |
|---|---|
| `GET /health`, `GET /api/v1/ready` | Liveness and honest provider/OCR readiness |
| `GET /demo-cases`, `GET /demo-cases/{id}` | Fictional demo metadata/input |
| `POST /conversations/normalize` | Ordered source messages |
| `POST /analysis` | Consented, grounded analysis with safe steps |
| `POST /ocr/extract` | Validated images -> editable text/manual recovery |
| `POST /qr/decode` | Local decode only, no URL fetch/payment |
| `POST /payment-intent/check` | Compare only actual supplied/decoded fields |
| `POST /feedback` | Minimal acknowledgement; no private content stored |

No DELETE saved-case endpoint because there is no saved-case store. No public unverified account-reputation service.

```sh
curl -s http://127.0.0.1:8000/api/v1/ready
curl -s http://127.0.0.1:8000/api/v1/conversations/normalize \
  -H 'Content-Type: application/json' \
  -d '{"text":"Bạn: Tôi cần thêm thông tin.\nNgười khác: Đây là nội dung minh họa.","consent_to_process":true}'
curl -s http://127.0.0.1:8000/api/v1/analysis \
  -H 'Content-Type: application/json' \
  -d '{"text":"Người khác: Gửi mã OTP cho tôi để xác minh ngay.\nBạn: Tôi chưa xác minh được danh tính của bạn.","consent_to_process":true,"source_type":"TEXT"}'
```

Errors use `{ "error": { "code", "message", "request_id", "retryable" } }`. Conversation maximum 20,000 characters/80 messages; screenshots maximum five files of 5MiB each and 12MP each. No raw user-content logs. Rate limits are process-local, not a distributed protection guarantee; public deployment requires edge quotas and explicit CORS origins. User-supplied URLs/QR are never automatically fetched.

## Reproducible checks

```sh
make test
make build
(cd backend && uv run --with pip-audit pip-audit --path .venv/lib/python3.12/site-packages --progress-spinner off)
# Running local services required:
make smoke
cd frontend && npx playwright install chromium && npm run test:e2e
# From repository root, no live provider configuration for fallback benchmark:
make evaluate
```

`data/synthetic_cases.jsonl`: 72 **authored fictional** cases from 18 correlated template families, 48 development / 24 family-held-out. `scripts/generate_dataset.py` reproduces them. `scripts/evaluate.py` measures naive keyword baseline vs grounded **rules-only fallback**; B1 live LLM and live contextual hybrid remain NOT RUN unless actually executed separately. It writes `evaluation/results.json` and `evaluation/metrics.md` from observed runs; those numbers are not real-world accuracy or prevention guarantees. No private customer data is included.

## Deployment and submission

Read `docs/DEPLOYMENT.md`. A real provider key plus owner-authorized cloud account/domain is required before public launch. `BACKEND_URL` is server-only and injected at frontend **build time** because rewrites are baked. Production CORS must be an actual allowlist, HTTPS and edge quotas configured, actual external URL smoke recorded. Do not expose DSH or private files through tunnels as a substitute.

`submission/BEFORE_User_Guide_A4.pdf` is a one-page draft; `submission/BEFORE_Pitch_Draft.pdf` is a 10-slide draft; both truthfully mark pending public deployment. Video storyboard is not an MP4 recording. Owner contact must be supplied. Regenerate PDFs after real evaluation/browser artifacts:

```sh
uv venv --python 3.12 .venv-tools
uv pip install --python .venv-tools/bin/python reportlab pypdf
.venv-tools/bin/python scripts/generate_submission_docs.py
make package
```

`submission/BEFORE_source.zip` is an allowlisted local source archive, excluding secrets, Git, dependencies, caches, raw private data and heavy outputs. Run secret/dependency scans and manually review before external publication. Package creation is not deployment, publishing or contest submission.

## Dependencies, assets, AI assistance and reuse

See `THIRD_PARTY_NOTICES.md` and dependency lockfiles for exact packages/licenses. No borrowed official logo, third-party analytics, proprietary fraud data or remote font dependency. Wordmark/CSS/UI are project-authored; all conversations are synthetic. Fonts in generated PDFs use host DejaVu (license attribution in notices). zxing/Tesseract are pretrained classical QR/OCR tooling; no local LLM/GPU/training dataset required. External LLM is operator-configured OpenAI-compatible service, not bundled and not yet verified live. Coding assisted by **DeepSeek Harness**, lead and delegated cx/gpt-6.1-sol agents; their outputs are reviewed and tested, not treated as factual fraud evidence.

## Safety limitations

This is informational support, not legal, banking, recovery or emergency advice. Pause sensitive actions and independently locate known official contacts. Do not share OTP/passwords/remote access. No signal does not establish safety; high concern does not establish criminal guilt. Synthetic evaluation cannot establish generalization. The current rules do not understand all Vietnamese slang, sarcasm, negations, OCR artifacts or adversarial context; even exact-grounded LLM output may misinterpret a source. No saved history/analyst graph is shipped before correct consent/access controls.
