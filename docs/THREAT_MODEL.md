# BEFORE threat model

## Assets and trust boundaries
Sensitive conversation/OCR/QR text lives in the active browser session and request memory. Provider API keys stay in backend environment only. Browser -> Next.js same-origin proxy -> FastAPI -> configured external LLM are separate boundaries. Uploaded bytes and provider output are always untrusted. Synthetic demo/evaluation fixtures are intentionally public, fictional data.

## Threats, controls, residual risk
| Threat | Intended control | Residual risk / release check |
|---|---|---|
| Chat/OCR prompt injection | Versioned extractor instructions, structured untrusted messages, no model tools, bounded JSON validation, exact quote grounding | A grounded quote can still be misinterpreted; extraction schema is not semantic proof. Test hostile output and fallback. |
| Hallucinated warning or account guilt | Drop unsupported source references/spans, controlled taxonomy, deterministic risk score, no account reputation source | LLM can select an irrelevant real quote; disclaimers and conservative scoring required. |
| Exfiltration via URLs/QR | No URL fetch, navigation or payment tool; render as text, decode locally | User may manually follow a displayed URL; warn that destination is unverified. |
| PII leaks in telemetry | No raw body/provider-response logging, generic Vietnamese errors, request IDs only | Hosting reverse-proxy/provider logs have separate policies, cannot promise universal deletion. |
| Resource exhaustion | Request/body/image-pixel/file-count bounds, timeout, concurrent-work cap, per-process rate limit | Multiple workers multiply process-local quotas; distributed edge quota needed at scale. Multipart buffering and image decoders need verification. |
| Malicious images | Byte sniffing, bounded Pillow load, no SVG, sanitized metadata, timeout-bounded local OCR | Native image/QR packages retain vulnerability risk; audit and pinned locks. |
| XSS/content injection | React text rendering, no raw HTML/Markdown rendering, restrictive security headers | Test hostile chat strings; upstream changes require re-review. |
| Cross-origin misuse | Explicit CORS list, same-origin proxy, JSON endpoints, no credentialed sessions | Public unauthenticated service is intentionally callable outside browser; CORS is not access control. |
| Proxy rate bypass | Ignore untrusted forwarded headers unless explicitly trusted; edge production limit | Next.js proxy can collapse client IPs to one local rate bucket. Production reverse-proxy quota must be configured. |
| Unconsented vendor disclosure | Explicit processing consent; active provider disclosure; images remain local OCR | Vendor retention/training policy must be reviewed by deployer; do not claim erasure there. |
| Unauthorized history access | No saved history, no database, result in browser React memory only | Other scripts/extensions on browser can access session data; local reset not vendor deletion. |
| Secrets in release archive | Allowlisted packaging, exclude dotenv/builds/caches, secret scanner | Automated scanning not proof of absence; manual review before publication. |

## Non-goals
No payment execution, identity verification, banking reputation, authorized fraud database, private chat monitoring or criminal attribution. No real-user history/analyst graph until access control and consent are designed.

## Independent review findings and release checks
Read-only frontend audit found pre-consent normalization and stale QR comparisons; both fixed with explicit consent and locked pending intent controls, covered by controlled browser regressions. Backend audit found native image work synchronous on the event loop, default multipart temporary disk spooling/part counts, and Starlette base HTTP errors bypassing the safe envelope. Resolved in final implementation with isolated deadline/CPU/memory-bound image subprocesses, kill/reap cleanup, bounded in-memory multipart parsing and safe Starlette base errors; final78backend tests and24production browser checks passed. Docker runtime revealed root-owned0600 copied source unreadable by nonroot user; COPY ownership fixed, nonroot CPU OCR/runtime and production proxy smoke then passed. Image build alone had not established deployability.

See docs/TEST_REPORT.md for executed evidence; entries above describe required controls, not a claim all tests have passed. Public deployment and live LLM remain separate verification gates.

## Incident response
Disable LLM configuration to limit third-party processing; stop API/proxy on suspected disclosure; rotate any exposed provider key via provider account; preserve content-free request IDs and configuration/version metadata; notify affected users via owner-approved channel. Do not copy private conversations into bug reports. Do not claim vendor data deletion without confirmation.
