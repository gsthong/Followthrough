# BEFORE implementation contract — v1

Authoritative source: attached BEFORE master prompt (796 lines), read in full by lead on 2026-11-23. New standalone project; no preexisting user app modified.

## Stack and ownership
- Python 3.12, FastAPI/Pydantic v2; Next.js App Router/TypeScript/CSS. Stateless server, no raw conversation persistence, no browser persistence of private text (in-memory React state only).
- Backend owner: all `backend/` except `backend/tests/` (QA can add tests after handoff).
- Frontend owner: all `frontend/`.
- Lead: contracts, root config, data, evaluation, integration, release docs.
- Prefix scores are deterministic per-prefix analyses; do not imply measured contextual LLM prefix performance.

## Routes and JSON
All user-facing messages Vietnamese; enums English. Errors `{error:{code,message,request_id,retryable}}`.
`GET /health` -> `{status:"ok"}`.
`GET /api/v1/ready` -> `{status:"ready", llm_configured:boolean, ocr_available:boolean, model_status:"LIVE_AI"|"RULE_ONLY_FALLBACK", provider_label:string}`. Configured is not connectivity verification.
`GET /api/v1/demo-cases` -> `{cases:[{id,title,description,label,synthetic:true}]}`.
`GET /api/v1/demo-cases/{id}` -> same metadata plus `text:string`.
`POST /api/v1/conversations/normalize` body `{text:string,consent_to_process:true}` -> `{messages:[{message_id:"m1",speaker:"USER"|"OTHER"|"UNKNOWN",text:string}]}`.
`POST /api/v1/analysis` body `{text:string,consent_to_process:boolean,source_type:"TEXT"|"SCREENSHOT_OCR"|"DEMO_CASE"}`; max 20000 chars, 80 messages. Response:
```
{
 case_id:string, verdict:"LOW_OBSERVED_RISK"|"CAUTION"|"HIGH_CONCERN"|"INSUFFICIENT_EVIDENCE",
 risk_score:number, summary_vi:string, model_status:"LIVE_AI"|"RULE_ONLY_FALLBACK",
 model_notice:string, messages:[{message_id,speaker,text}],
 evidence:[{evidence_id,message_id,quote,char_start,char_end,signal_type,interpretation,strength}],
 stages:[{stage,first_observed_message_id,supporting_evidence_ids:string[],reasoning:string}],
 sensitive_actions:[{action_type,status,evidence_ids:string[],amount:number|null}],
 timeline:[{message_id,risk_score,verdict}],first_warning_message_id:string|null,
 reason_codes:string[],unknowns:string[],contradictions:string[],recommendations:string[],
 data_provenance:string[],safety_disclaimer:string,analyzed_at:string
}
```
Quote offsets refer to original message text, Python codepoint offsets (frontend highlights by message ID, not JS offset slicing).
`POST /api/v1/ocr/extract` multipart `files` 1–5 and `consent_to_process=true` -> `{items:[{source_id,filename,text,status:"OK"|"MANUAL_REQUIRED",message}],text:string}`. Local Tesseract when installed; explicit manual-edit recovery if unavailable. No external OCR.
`POST /api/v1/qr/decode` multipart `file` -> `{payload,format,fields:{amount?:number,payee?:string,purpose?:string,domain?:string},warnings:string[]}`. Local decoder, no outbound fetch.
`POST /api/v1/payment-intent/check` body `{claimed_amount?:number,claimed_payee?:string,claimed_purpose?:string,qr_payload:string}` -> `{overall_state,comparisons:[{field,status,explanation}],disclaimer:string}`. Backend reparses QR, does not trust client-derived fields.
`POST /api/v1/feedback` `{case_id:string,helpful:boolean}` -> `{accepted:true,stored:false}`.
No DELETE case route: no server-side saved cases. Reset clears browser memory and file selection; server processing buffers expire when request returns, vendor retention separate.

## API transport
Frontend uses same-origin `/api/v1/*` and `/health` rewrites to `BACKEND_URL` (server-only env, default http://127.0.0.1:8000). Production CORS explicit list, no wildcard. No secrets in browser.

## Security / algorithms
- No user URL fetch, remote tool, payment action, account reputation, or guilt claims.
- Deterministic extractors must handle benign negations (e.g. never share OTP), actual request vs safety advice, urgency alone never high concern.
- Live LLM adapter uses bounded structured extraction JSON; source quote validation drops hallucinated evidence and model-generated prose is not treated as trusted fact.
- Each prefix must be evaluated only with that prefix. Return index as uncalibrated, not probability.
- Max five 5MiB files, total 25MiB (+ bounded multipart overhead), 12MP per image; sniff PNG/JPEG/WebP, sanitize metadata, local bounded OCR subprocess with timeout. Rate and concurrent-work limits; no raw request/response logs.
- No configured live model: honest RULE_ONLY_FALLBACK, still functional with grounded deterministic rules.

## Shared demo fixture
Lead writes `data/demo_cases.json`: array of metadata above + text. Backend reads relative to root via pathlib, Docker copies data. Evaluation data is separate `data/synthetic_cases.jsonl`.

## Acceptance
Backend pytest, frontend tsc/build, real local HTTP smoke, Playwright desktop+360px. Fake-provider tests must be distinguished from real live LLM calls. Public deployment requires external authorization; never publish autonomously.
.