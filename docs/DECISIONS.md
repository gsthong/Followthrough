# Implementation decisions

## 2026-11-23 — Standalone project (accepted)
User requested momebeo; parent is not a Git repository. Create only this project and do not modify sibling work. Modular monolith with FastAPI/Pydantic v2 and Next.js/TypeScript; Python 3.12 via uv because system 3.14 may lack binary dependencies. Reassess only if dependency checks fail.

## 2026-11-23 — Stateless privacy-first MVP (accepted)
No raw conversations/screenshots persisted; no login, history, database, analytics, or third-party browser assets. Active result remains in React memory; refresh loses it. Reset clears it. Vendor retention cannot be promised. Backend only processes in-memory request artifacts. No DELETE endpoint without saved cases. Reassess history after P0 gates.

## 2026-11-23 — Honest AI availability (accepted)
No model credentials present. Implement an OpenAI-compatible structured extractor and bounded fallback; fallback is explicitly not live AI. Never reuse DSH's internal credentials or imply configuring a provider verifies connectivity. External live testing/deployment pending authorized credentials. Reassess once user configures environment.

## 2026-11-23 — OCR deployment (accepted)
Use local CPU Tesseract via bounded subprocess if binary/languages available, otherwise an editable manual-correction path. No screenshots transmitted to an OCR vendor. QR decoded locally with zxing-cpp/Pillow. No fetched URLs or payment capability.

## 2026-11-23 — Temporal scope (accepted)
Use independently recomputed rule-prefix risk timeline. Full-conversation LLM evidence is not projected into previous prefixes. This avoids future leakage without claiming expensive per-prefix contextual inference. Evaluation must distinguish rules-only from live model modes.

## 2026-11-23 — External actions (accepted)
Only local ordinary development authorized. No public deployment/push/purchase without explicit user authorization and necessary account access. Provide runnable deploy artifacts and honest blocked status rather than invented URL. Contest facts remain user-supplied until official sources can be verified.
