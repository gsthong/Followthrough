# BEFORE frontend

Vietnamese-first Next.js App Router UI. Requires Node >=20.9; verified with Node 26.13.0. Pinned resolutions in package-lock.json. Dependencies: Next.js 16.4.6 (MIT), React/React DOM 19.3.1 (MIT), TypeScript 5.9.3 (Apache-2.0), Playwright 1.65.1 (Apache-2.0). No external fonts, trackers or UI asset services. Original CSS and interface; AI coding assistance through DeepSeek Harness.

## Local commands

```sh
npm ci
npm run typecheck
BACKEND_URL=http://127.0.0.1:8000 NEXT_TELEMETRY_DISABLED=1 npm run build
npm run start
```

`BACKEND_URL` is server-only and baked into rewrites at **build time**. Never put provider secrets in frontend variables. API calls use same-origin `/api/v1/*`, no-store fetch and generic controlled errors. `npm run dev` is optional product development (not the DSH GUI).

Routes: `/`, `/analyze`, `/results/[id]`, `/demo`, `/privacy`, `/about`. Conversation, uploads, consent, results and QR state exist only in React memory. Reload loses them. The opaque results URL is **not** shareable or persisted. Reset invalidates outstanding responses and drops local references; it cannot revoke a vendor request already sent. Text normalization and OCR require UI consent. Analysis fallback is explicitly labeled `RULE_ONLY_FALLBACK` when no live model is used. Readiness configuration is not a connectivity claim. Timeline is explicitly rule-based per prefix even if final extraction uses AI.

## Browser verification

Start the real backend at port 8000 first for real API journeys. Playwright starts/stops the production frontend automatically (or reuses port 3000 outside CI). Build before tests.

```sh
npx playwright install chromium
npm run test:e2e
# Optional external managed frontend:
PLAYWRIGHT_BASE_URL=http://127.0.0.1:3000 npm run test:e2e
# No backend required for these static/client transport-isolation tests:
npx playwright test tests/static.spec.ts tests/isolation.spec.ts
```

Desktop 1440px and mobile 360px projects run serially to bound memory. `journeys.spec.ts` exercises the real backend for analysis, normalization, demos, QR decode/intent, and an OCR upload/correction journey. The committed QR fixture was generated locally with zxing-cpp and contains only `https://example.invalid/before-synthetic`; no live destination is opened. A separate OCR-unavailable response and one quota response are deliberately mocked for repeatable recovery checks. `isolation.spec.ts` uses deliberately fake API transport fixtures only to test client consent and request race isolation, not model quality. Screenshots are actual browser captures in `artifacts/` and test failures in `test-results/`.

Arch Linux is not officially supported by Playwright; installation used its Ubuntu 24 fallback browser successfully. No real live-model claims are made from these tests. Root test report records latest actual outcomes.

## Container

Build with **frontend as Docker context**:

```sh
docker build --build-arg BACKEND_URL=http://backend:8000 -t before-frontend .
```

Standalone production output runs as the node user on `0.0.0.0:3000`; no replacement DSH GUI or public deployment is started by this configuration.
