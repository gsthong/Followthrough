# FOLLOWTHROUGH v1 shared implementation contract

Spec fully read265lines by lead. Original SHA2563ffad8f86845b656d6ec4bd0cdd58f0fa8c1d78d62eb4e11787430923a8a96cb. Active project under followthrough/; root BEFORE legacy remains recoverable on archive/before branch. FOLLOWTHROUGH never invokes old BEFORE pipeline. New root entry points will direct here; old containers stopped at cutover, no volumes deleted.

## Ownership
- backend-engineer owns followthrough/apps/api/ only (DB, schemas, migrations, domain, engine, provider, API, worker, tests).
- frontend-engineer owns followthrough/apps/web/ only.
- integrations-engineer owns followthrough/connectors/ only (pure adapters+Slack routes factory via explicit bridge).
- lead owns root config, followthrough/docs, fixtures, scripts, contracts, integration and release. No owner changes shared contracts without agreement.

## Architecture
FastAPI+Pydantic2+SQLAlchemy2 synchronous DB with psycopg3 Postgres (SQLite isolated tests only). Durable jobs/outbox, transaction+history+version atomically. API and python worker same engine. PostgreSQL16Docker. Next16/React19 TS frontend; reuse installed runtime via package manager not private user data. Private tenant session token SHA256stored server-side, HttpOnly same-origin cookie frontend route proxy; no exposed secrets. No private unauthenticated endpoints. Demo sessions isolated fictional workspaces, explicitly synthetic. Credentials env only (presence not connectivity); no calls external without configured authorized settings. No LLM: manual CRUD works, ingests fail safely with explicit AI_UNAVAILABLE; deterministic fixture provider only explicitly marked demo and tests. No heuristic passed off as AI.

## Frontend transport/auth
Next route handler `/api/[...path]` forwards browser calls to server-only BACKEND_URL (defaulthttp://127.0.0.1:8100), forwards `ft_session` HttpOnly cookie as Authorization Bearer. Browser never supplies workspace ID except server response context. Auth routes same proxy: POST `/api/v1/sessions/demo` -> backend returns `{token,workspace,project,person}`; proxy consumes token and sets cookie SameSite=Lax,HttpOnly,Secure prod, never returns token to JS. GET `/api/v1/session`; POST `/api/v1/session/logout` expires cookie. Proxy forbids cross-origin unsafe methods via exact Origin compare (same-origin test; allow missing origin for local CLI). No raw body logs or cache. All responses no-store. Production APP_BASE_URL required for HTTPS/webhooks.

## API JSON (backend routes /v1, frontend prefix /api)
Error `{error:{code,message,request_id,retryable}}` Vietnamese, validation no raw input.
GET /health -> `{status:'ok'}`; GET /ready -> `{database:boolean,llm_configured:boolean,model_status:'LIVE_CONFIGURED'|'UNAVAILABLE',worker:string}` no claim live connectivity.
POST /v1/sessions/demo ->201 `{token,workspace:{id,name,timezone,automation_policy},project:{id,name},person:{id,display_name},synthetic:true}` create unique per-session workspace+seed people/project+3 synthetic tasks and labeled example sources. Rate-limited public route, token random opaque.
GET /v1/session -> same workspace/project/person sans token.
POST /v1/session/logout ->204 revoke current token.
POST /v1/workspaces/{workspace_id}/demo/reset -> current isolated workspace only, reset own fixtures/proposals/jobs safely no external destination.
GET /v1/projects -> `{items:[{id,name}]}`.
GET /v1/people -> `{items:[{id,display_name,aliases}]}`.
GET /v1/tasks?project_id=&status=&search= -> `{items:Task[]}`.
Task `{id,workspace_id,project_id,title,description,owner_id:null|string,owner_name:null|string,status:'open'|'in_progress'|'blocked'|'done'|'cancelled',due_date:null|'YYYY-MM-DD',due_precision:'date'|'unknown',version:int,sync_state:'not_connected'|'pending'|'synced'|'failed'|'reconciliation',created_at,updated_at,manual_locks:string[]}`.
POST /v1/tasks `{project_id,title,description:'',owner_id:null,due_date:null}` ->201Task (manual source provenance).
GET /v1/tasks/{id} ->Task plus `{evidence:Evidence[],history:TaskEvent[],dependencies:[]}`.
Evidence `{id,source_event_id,quote,char_start,char_end,provider,occurred_at,source_url:null|string,unavailable:boolean}`.
TaskEvent `{id,operation,prior_version,new_version,patch,before,actor,created_at,evidence_ids:[]}`.
PATCH /v1/tasks/{id} `{expected_version,patch:{title?,description?,owner_id?,due_date?,status?}}` ->Task, manual locks fields. stale409.
POST /v1/tasks/{id}/undo `{expected_version}` ->Task compensating mutation no audit deletion, reject stale/external conflicted undo.
POST /v1/ingest/text `{project_id,text,occurred_at:ISO,timezone:'Asia/Ho_Chi_Minh',actor_id:null|string,source_type:'manual'|'meeting',consent_to_process:true,fixture_mode:false,external_event_id?:string}` ->202 `{job_id,source_event_id,model_status:'QUEUED'|'DEMO_FIXTURE'}`. user text max20000. Fixture mode accepted only isolated demo sessions and EXACT controlled demo input templates; never arbitrary user content. Nonfixture without configured model ->503 AI_UNAVAILABLE (manual workflows usable).
POST /v1/ingest/transcript sameJSON shape text+source_type meeting (file parses in browser txt/md/vtt/srt, original text review; no misleading ASR). ASR upload endpoint may503ASR_UNAVAILABLE until credentialed adapter available; no fake recording.
GET /v1/jobs/{id} -> `{id,state:'pending'|'running'|'succeeded'|'failed'|'retry',attempts,error:null|string,result:{proposal_ids:[],task_ids:[],ignored:int,model_status:string}|null}`.
POST /v1/jobs/{id}/retry -> job metadata current workspace, bounded retry.
GET /v1/proposals -> `{items:Proposal[]}`.
Proposal `{id,operation:'CREATE'|'PATCH'|'LINK_EVIDENCE'|'COMPLETE'|'REOPEN'|'CANCEL'|'PROPOSE_DEPENDENCY'|'ASK_CLARIFICATION'|'NO_OP',target_id:null|string,expected_version:null|int,patch:object,evidence:Evidence[],reason_codes:string[],status:'pending'|'accepted'|'rejected',title:string,uncertainties:string[],created_at}`.
POST /v1/proposals/{id}/accept `{patch?:object}` -> `{proposal,task:Task|null}`. reject stale409; ambiguous owner unresolved can leave null, no invented identity. CANCEL/COMPLETE always review except trusted mapped TrelloDone event. Defaultbalanced creates explicit grounded CREATE automatically only eligible conditions; observe always review. PATCH unclear requires review.
POST /v1/proposals/{id}/reject ->proposal.
GET /v1/briefs/today -> `{due_today:Task[],overdue:Task[],waiting:Task[],needs_review:int,summary:string}` using workspace tz correct current date.
GET /v1/decisions -> `{items:[{id,statement,evidence:[],created_at}]}`.
GET /v1/integrations -> `{items:[{provider:'slack'|'trello'|'asr',status:'setup_required'|'connected'|'degraded'|'paused'|'simulated',capabilities:string[],message:string}]}`.
PATCH /v1/settings `{automation_policy:'observe'|'balanced'|'proactive'}` ->workspace.
GET /v1/demo/scenarios -> `{items:[{id,title,description,steps:[{text,actor_alias,source_type,occurred_at,expected_operation}]}]}` exact fixture scenario31? standard API docs lifecycle create/update/link/block/complete with oneID.

## Backend/integration bridge
Connectors are isolated Python package at followthrough/connectors. Backend may import only after lead wiring. Integrations owner writes `slack.py` factory `make_slack_router(bridge)`; `trello.py` async adapter `TrelloAdapter` with create/update/get/reconcile contract. `bridge` methods async:
`slack_context(team_id,channel_id,user_id)->dict|None` returns `{workspace_id,project_id,person_id,is_admin,enabled,bot_user_id}` from verified mappings (None never process).
`enqueue_slack(context,event_id,source_object_id,revision,text,occurred_at,thread_id,kind,metadata)->dict` durable no LLM in ack.
`slack_command(context,command,text)->dict` BlockKit; optional unavailable operations honest.
`slack_action(context,action_id,value)->dict` rejects unsigned/unmapped users.
Routes `/webhooks/slack/events`, `/interactions`, `/commands`; signing verifier raw bytesHMAC,5min replay bound; maxbody128KB, ignore bots/disabled channels/retries persisted event unique. Admin enrollment through authenticated API, not automatic channel trust.
Trello adapter only HTTP transport and idempotent stable marker; backend owns DB mappings/outbox. Suggested adapter methods async `verify()->dict`, `create(task:dict,operation_key:str)->dict`, `update(card_id,task,operation_key)->dict`, `read(card_id)->dict`, `reconcile(canonical_id)->dict|None` returning `{external_id,external_url,remote_revision?,status?}`. Credentials from passed config object/env, no fake connected. On uncertain create result raise `ReconciliationRequired` not blindly retry; canonical marker in card description before creation.

## DB/worker safety
Idempotency uniqueness workspace+provider+external_event_id and object+revision. Expected version modifications. Strict workspace/project scoping for all task/proposal/event/retrieval/mapping. Source actor validated membership, no text-derived authority. Durable lease job claims FOR UPDATE SKIP LOCKED, stale leases retries. Outbox taskversion+provider+destination+op unique. No uncertain merge or overwrite manual locks; old event time cannot regress newer state. Unsupported candidate/quote dropped or review, not tools. Dependency cycle/self invalid. Safe cleanup token expiry and raw retention docs accurate, never raw logs.

## Live extractor and fixtures
Prompt file versioned, OpenAI-compatible schema output+json fallback with at most2attempts and30secglobal deadline, exact offset grounding, scope refs validation. Return draft operations not side effects. Context tasks bounded within current project, fuzzy lexical shortlist plus model resolution; deterministic fake data restricted sample scenario mode marked DEMO_FIXTURE, custom input unavailable without LLM. Time anchored event tz Vietnamese normalization mai/ngàyDD/MM/date-only, ambiguous cuối tuần requires review.

## Gate
Backend unit+real Postgres migration/concurrency tests; production frontend build; browser lifecycle create/update/link with exact sameID, evidence/history, review accept/reject+undo, stale409 and tenant isolation. Integration tests mocked clearly separate from realSlack/Trello/liveAI. Public deployment pending explicit cloud authority+credentials. No public auth bypass.
