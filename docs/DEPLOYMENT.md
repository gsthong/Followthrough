# Deployment runbook — NOT YET DEPLOYED

No public URL has been created or verified. Local development is authorized; public deployment, paid services and repository publication require the owner's explicit authorization and account access. Supplied contest requirements are not independently verified.

## Local host path
Prerequisites: Node >=20.9, npm, uv with Python 3.12. From root:

```sh
make install
make dev
# Browser: http://127.0.0.1:3000 ; API: http://127.0.0.1:8000
# Another shell:
make test
make build
make smoke
make evaluate
```

The runner binds loopback only and terminates both children on Ctrl-C. Do not run dev and production/container services on the same ports. OCR on host requires Tesseract and Vietnamese/English traineddata; without it manual correction is available and reported honestly.

## Docker local integration

```sh
cp .env.example .env
# Configure only values supplied by account owner; never commit .env.
docker compose config --quiet
docker compose up --build -d
BEFORE_BASE_URL=http://127.0.0.1:3000 python3 scripts/smoke.py
docker compose down
```

Compose is local-only with loopback published ports, no-new-privileges, all capabilities dropped, API health dependency and bounded temporary filesystem. Backend image includes local CPU OCR; verify `ocr_available` and perform an OCR smoke, not just package installation. Container build success is distinct from runtime test success. No data volume because no saved user cases.

## Live AI configuration
Set LLM_BASE_URL to the owner's real OpenAI-compatible `/v1` API base, LLM_API_KEY and LLM_MODEL. Never invent model names or reuse DSH credentials. Base URL is privileged operator configuration, not user input. Exact supported environment names live in backend config and .env.example.

Before publication:
1. Review provider's privacy/retention/training policy; update user-facing disclosure and provider label accurately.
2. Use a quota-limited server-side key, configured timeout/concurrency/rate caps, and actual model supporting constrained JSON or schema mode.
3. Run `cd backend && uv run python ../scripts/check_live_ai.py` for configuration-only preflight (no model request). After account owner explicitly permits sending synthetic fixtures and any provider charges, run `uv run python ../scripts/check_live_ai.py --allow-live`. It checks three actual model calls, LIVE_AI status, source quotes and expected high/benign/ambiguous bands; exits nonzero for fallback or failed expectations. Never infer successful inference from configuration alone.
4. Run model-failure/timeout tests and inspect safe errors/no secrets in logs.
5. Record model, date, actual latency/usage and limitations separately from deterministic fake-provider tests.

## Owner-authorized public topology
Frontend Next.js on a chosen Node-compatible public host; FastAPI backend on a Docker-compatible public host. No free-tier or quota claims are assumed. Set the actual public frontend domain in backend CORS_ORIGINS; never wildcard production. Set BACKEND_URL at frontend **build time** because Next rewrites are baked into the build; no NEXT_PUBLIC provider keys. Keep backend direct exposure protected with edge quotas. Bind service according to host PORT requirements and ensure HTTPS.

Use provider dashboards/CLI only with explicitly authorized account. Never push private source or use a temporary public tunnel as an unapproved deployment. Configure edge per-client rate limiting: process-local API limits alone do not scale across workers and reverse proxy can share one source-IP bucket.

## Public acceptance checks (pending)
- Fresh external browser opens landing, demo, privacy without login/local machine dependency.
- `/health` returns 200; readiness reports model/OCR state without secrets. Configured readiness does not establish connectivity.
- Actual model call works with supplied synthetic input; bounded failure returns honest fallback.
- Run high-concern, hard-negative and ambiguous flows, exact source citations and reset.
- Test image correction, QR unknown fields, malformed/large upload, quota recovery and CORS.
- Inspect production response security headers, caches (private API responses must not be cached), TLS and dependency audit.
- Check host access/error logs do not capture request bodies, URLs carrying private text, vendor output or secrets.
- Publish the verified URL in guide/README only after observed external smoke. Regenerate PDFs and source ZIP.

## Rollback
Revert to last locally tested commit/build, disable live provider by removing model config if necessary, revoke leaked keys at owner provider account. Stop public traffic on privacy incident; do not silently change vendor processing. There is no BEFORE database to restore; vendor retention remains separate.
