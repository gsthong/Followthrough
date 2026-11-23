# Architecture — modular, stateless monolith

## Request path
Browser (Next.js App Router, accessible Vietnamese UI, React memory) → same-origin Next.js rewrites → FastAPI `/api/v1` → normalization → bounded evidence extraction (deterministic rules + optional OpenAI-compatible LLM) → exact quote/span validation → deterministic ordinal risk aggregation → Vietnamese safety explanation and independent per-prefix rule timeline.

Images → byte/type/dimension validation → local Tesseract OCR when installed → editable text review → normal analysis. Failure produces MANUAL_REQUIRED rather than fabricated text. QR images → local zxing decode → bounded payload parser → actual fields only → conservative intent comparison. No user URL fetching or payment interface.

## Boundaries
- HTTP adapters validate and map errors; domain scoring/grounding is unit-testable.
- LLM is an untrusted extractor, never a judge or tool executor. Credentials environment-only. Provider failures are explicit RULE_ONLY_FALLBACK; readiness configuration is not connectivity verification.
- Full-conversation LLM evidence must not be reused for earlier prefixes. Timeline is independently recomputed rules-only, disclosed in UI/docs.
- No database, raw-content history, analytics, external image hosting, browser local/session storage or account required. Results expire with React session/reset; vendor retention independent.
- Demo repository reads fictional fixtures from data/demo_cases.json. Synthetic evaluation uses separate versioned JSONL with family-wise split, no real-world accuracy claims.

## Deployment topology
Two services: Next.js frontend and Python API. Docker provides local reproducibility; backend image installs CPU OCR dependencies and Vietnamese/English language packs. External frontend routes proxy `/api/v1` and `/health` to backend. Provider and deployment secrets configured by account owner, never browser bundle. Public frontend origin allowlisted on backend; production quotas/edge protection must be set by operator.

## Complexity consciously deferred
Persistent case history, real reputation feeds, multi-tenant auth, bank/MoMo integration, trained models, campaign graph and mobile app. None is needed to run a meaningful grounded consumer workflow. See docs/DECISIONS.md and API_CONTRACT.md for exact transport and privacy choices.

## Definition of trustworthy operation
Source quotes match original text, requests require explicit consent, errors have safe messages/request IDs, malformed provider outputs cannot create unsupported citations, benign urgency is not by itself high concern, unknown QR fields stay unknown, and matching a QR never guarantees safety. Verification evidence lives in docs/TEST_REPORT.md, not this architecture description.
.