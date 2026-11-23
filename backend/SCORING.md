# Backend behavior and provisional scoring

## Interface / operation

From `backend/`, install `uv sync --python 3.12 --frozen`; run `uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers`.
Evaluation imports `app.services.analysis.analyze(text, *, consent_to_process=True, source_type='TEXT', provider=None)` asynchronously. Return is `AnalysisResponse`; use `.model_dump(mode='json')`. The HTTP analysis and normalization routes require explicit consent; service callers must be trusted scripts that have obtained consent or use synthetic inputs. OCR multipart also requires `consent_to_process=true`.

Configured adapter uses only explicitly set `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_TIMEOUT_SECONDS` (default12), `PROVIDER_LABEL`. It does not discover other credentials. Readiness configuration is not a connectivity test. Production fake provider selection is impossible: `FakeProvider` requires explicit Python injection and exists for deterministic tests only. JSON-schema output falls back once to JSON-object output on unsupported structured format, bounded by a total provider timeout and65,536-byte response limit. Invalid results cause truthful rules-only fallback. Interpretations are controlled templates, never raw model prose.

Other settings: `CORS_ORIGINS` JSON array (no wildcard by default), `MAX_CONCURRENT_WORK=3`, `RATE_LIMIT_PER_MINUTE=30`, `REQUEST_TIMEOUT_SECONDS=40`, `DEMO_DATA_PATH` optional. Root `.env` is loaded, unknown keys ignored. Use one Uvicorn worker for the documented in-process quotas; multiple workers/instances need ingress-wide quota and request limits. Run with `--no-proxy-headers` unless deployment config explicitly trusts its own known reverse proxy; untrusted forwarded-for headers must not alter the address used for rate limits.

## Decision rules (ordinal, uncalibrated; not probabilities)

Each distinct signal counts once, so repeating a phrase cannot inflate a score without bound:

| Signal | Weight |
| --- | ---: |
| CREDENTIAL_OR_OTP_REQUEST / REMOTE_ACCESS_REQUEST |72 each|
| UPFRONT_PAYMENT_REQUIREMENT |38|
| SECRECY_OR_ISOLATION |25|
| UNREALISTIC_REWARD |24|
| PROGRESSIVE_COMMITMENT / CONTEXT_PAYMENT_MISMATCH |22 each|
| PAYEE_CHANGE |20|
| AUTHORITY_IMPERSONATION |18|
| URGENCY_PRESSURE |12|
| SENSITIVE_PAYMENT_REQUEST |8|
| CHANNEL_SWITCHING |5|
| IDENTITY_VERIFICATION_GAP |4|
| LINK_REQUEST |3|
| BENIGN_CONTEXT |0|

Sum capped100. HIGH_CONCERN >=60; CAUTION >=30. Urgency, ordinary payment, link or channel-switching alone/combined cannot exceed29. Short uncorroborated inputs abstain: fewer100 message-text characters without benign evidence, or <=3 messages without adverse signals beyond benign/payment. Severe explicit OTP/remote requests can independently warn HIGH even in one message, without alleging criminal intent.

Normalization preserves source Unicode and Python codepoint offsets. Protective negations and questions about paying are excluded from adverse deterministic extraction; USER-speaker requests are not attributed to the other party. This is conservative but imperfect pattern matching, not contextual understanding. Nonrecognized speaker labels stay UNKNOWN. Sentences retain dots between amount digits. Monetary extraction requires explicit VND/đ/triệu/nghìn/k denomination; bare account-like numbers are not amounts.

All quotes must exactly match their message and offsets. Invalid IDs/quotes are dropped. A grounded quote does not prove a model's semantic signal label is correct. The rules do not claim comprehensive negation, sarcasm, hypothetical, entity, contradiction or payee-change understanding. Taxonomy supports all specified model signals; only a bounded subset is deterministically recognized. Contradictions remain empty unless implemented; unknown identity is disclosed rather than fabricated.

Timeline is independently recomputed from each prefix using deterministic rules only; no future text and no full-dialogue live-model evidence is reused for prior points. Final live result and final rules timeline may differ; notice states this. First warning is earliest CAUTION/HIGH prefix (not necessarily first HIGH). This is not evidence of measured contextual-LLM early warning.

## Images, QR and data lifecycle

Only explicit uploads. Limits:5 files,5MiB each,26MiB HTTP request bound (includes multipart overhead),12MP image,20,000 text characters,80 messages; other JSON requests128KiB. PNG/JPEG/WebP content is sniffed and decoded, RGB metadata removed; filenames are not returned. Local Tesseract stdin/stdout has6-second per-image timeout, process killed and reaped on timeout/cancellation. No external OCR. Missing language packages/engine or failed OCR gives MANUAL_REQUIRED and empty text, never invented text. Multipart spool threshold is explicitly26MiB (equal to the total guarded request bound), so accepted uploads stay in bounded RAM rather than rolling to temporary disk. Parser limits5 files/1 field for OCR and1 file/0 fields for QR apply before endpoint processing; files are always closed. Pillow decoding, metadata stripping and zxing QR run in an isolated Python subprocess with no model credentials,512MiB address-space limit,8-second CPU limit and10-second wall deadline. Workers are killed/reaped on timeout or cancellation; output is bounded40MiB for sanitized PNG and64KiB for QR. OCR output is bounded80KiB. Vendor text retention is separate from BEFORE. No input URL is fetched, no money movement exists.

Local zxing QR returns exact bounded payload. URL QR only parses a hostname, no reputation or ownership claim. EMV payment fields are exposed only after valid structural parsing+CRC16; initial verified parser conservatively accepts ASCII EMV payloads only, not all VietQR or Unicode EMV encodings. Merchant name in field59 is self-declared, not verified account owner. Amount comparison only for VND currency704. Unknown fields stay UNKNOWN. Match is consistency, never safety.

No raw request/response/content logs; Uvicorn access logging disabled in documented commands/container. Feedback acknowledged without storing. No case history, deletion endpoint or background retention. Random opaque case IDs only exist in returned response. Structured error bodies omit Pydantic input/error context. No provider error bodies are exposed. Global request deadline covers async operations and kills active image/OCR children on cancellation. Kernel resource limits and process-isolated deadlines bound native work, but deployment still needs total-container resource budgets; up to3 children can each use512MiB address space. Use ingress body limits and per-container memory/CPU caps as defense-in-depth.

## Tests and limitations

Tests use synthetic fixtures and mocked provider transports, plus real local image/QR decoding. No live model result or public deployment is claimed. Seeded benchmark evaluation is lead-owned. Generalization, fraud probability calibration, perfect injection defense and real-world identity verification are not established.
