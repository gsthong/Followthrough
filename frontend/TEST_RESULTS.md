# Observed frontend verification

Date: 2026-11-23, local Asia/Ho_Chi_Minh. No public deployment or live model credentials used. Backend and browser analyses used honest RULE_ONLY_FALLBACK. Synthetic inputs only.

## Commands actually executed

- `npm install --no-fund --no-audit`: 31 packages installed, exit 0.
- `npm run typecheck`: exit 0 repeatedly, including final suite.
- `NEXT_TELEMETRY_DISABLED=1 npm run build`: exit 0, Next 16.4.6; static landing/about/analyze/demo/privacy/404 and dynamic `/results/[id]`.
- `npm audit` and `npm audit --omit=dev`: each reported **found 0 vulnerabilities**.
- `npx playwright install chromium`: exit 0; OS warning Arch unsupported, Ubuntu24 fallback used successfully.
- Final `npm run test:e2e && npm run typecheck`: **24 passed**, exit 0. Desktop 1440×1000 and mobile 360×800, one worker. Playwright started/stopped the production frontend automatically, real backend on local port8000.

## Real vs controlled test coverage

24 total: 12 per viewport.

- **2 static** tests (one each viewport): landing capture, responsive route overflow checks, consent, invalid file, reset, missing ephemeral result and keyboard focus.
- **6 deliberate transport-isolation fixtures**: mocked responses prove no normalize request before consent, locked QR fields during pending compare, result clearing after intent edits, and reset ignoring late analysis success. These do not measure backend or AI behavior.
- **16 journey tests**: real API demo/analysis/exact source quote click+highlight; real normalize/speaker edit; memory-only refresh/reset; benign urgent payment not high and ambiguous abstention; real local QR decode/intent unknown fields/no outbound fetch; actual OCR upload/manual edit/analyze; public page privacy/overflow/no external assets. Two of these deliberately force OCR unavailable responses and two force one HTTP429 before a real retry, for deterministic UI recovery.

Real OCR on this host returned a usable recovery path; it is not evidence of Vietnamese OCR transcription quality. QR fixture contains reserved domain `https://example.invalid/before-synthetic`, generated locally using zxing-cpp, never fetched.

## Failures discovered and corrected

Initial static selectors matched Next's built-in route-announcer alert as well as application errors; scoped to `.error-box[role=alert]`. Initial end-to-end run exposed backend ambiguous verdict defect, handed to backend owner and fixed there. Repeated disclaimer/exact heading queries were corrected to account for duplicate copy and visible `?` icon; final assertions verify verdict CSS class and text, not weaken expected behavior.

Security review fixes: explicit normalization consent; OCR consent multipart flag; disable text/upload/speaker while request pending; request version invalidation on reset/unmount; QR intent fields disabled while comparing; demo fetch cannot repopulate cleared session. No private browser persistence or unsafe HTML rendering.

## Actual screenshots

- `artifacts/landing-desktop.png`: actual 1440px production landing capture.
- `artifacts/result-mobile.png`: actual 360px real backend demo result, source quote highlighted and fallback label visible.

Artifacts/reports are not source deliverables or public deployment. Root integrator may copy inspected screenshots into submission materials. Every managed frontend/test job was collected; no frontend process remains running at handoff.

## Remaining boundaries

No live LLM inference tested (no credentials), no public hosting authorized, no real payment or account-reputation integration. Scores are uncalibrated indices; timelines are explicitly rule-based independent prefixes. Accessibility checks cover keyboard-visible focus and mobile overflow, not a comprehensive WCAG audit. Dockerfile is ready for frontend-context standalone build; lead owns actual container integration/report.
