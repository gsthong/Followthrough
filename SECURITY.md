# Security Policy

## Supported Versions

Active security maintenance applies to the current `master` / `followthrough` branches (`followthrough/` application stack). The archived `archive/before` branch is kept only for historical reference.

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities, leaked credentials, or tenant-isolation bypasses.

Instead, report vulnerabilities privately via:
- **GitHub Security Advisories:** *Security → Advisories → Report a vulnerability* in this repository, or
- **Email:** `gsthong869@gmail.com`

Please include a clear description, steps to reproduce, affected files/endpoints, and potential impact. We will acknowledge reports within 72 hours and coordinate a fix before public disclosure.

## Security Architecture & Invariants

FOLLOWTHROUGH enforces strict server-side boundaries (see [followthrough/docs/THREAT_MODEL.md](followthrough/docs/THREAT_MODEL.md)):

- **Tenant isolation:** Every task, proposal, source event, evidence item, dependency, and retrieval query is scoped by authenticated `workspace_id` and `project_id`.
- **Session security:** Browser API calls go through the Next.js `/api/[...path]` route proxy using `HttpOnly`, `SameSite=Lax` cookies (`Secure` in production) with exact `Origin` verification on unsafe methods. Tokens are SHA-256 hashed in PostgreSQL.
- **Prompt injection defense:** Conversation text is treated strictly as untrusted data. The LLM outputs structured draft proposals only—it never executes tools or mutates the database directly. All mutations pass deterministic authority, `expected_version`, and evidence-offset validators.
- **Webhook & external write safety:** Slack webhooks verify raw-body HMAC signatures with a 5-minute replay window. External Trello/Calendar writes require explicit workspace authorization and idempotent outbox keys.
- **Consent & zero secret logging:** Audio transcription, screenshot OCR, and AI ingestion require explicit `consent_to_process`. Credentials are read from server-side environment variables only and never logged or exposed to the browser.
