# FOLLOWTHROUGH project state

Updated 2026-11-29 Asia/Ho_Chi_Minh. Execution owner lead. Full 265 line 54,726 bytes master spec read/copied with SHA256 3ffad8f86845b656d6ec4bd0cdd58f0fa8c1d78d62eb4e11787430923a8a96cb. BEFORE pipeline replaced, recoverable on archive/before c684bd5. Active branch `nth` (branched from `origin/followthrough` `b71cb86`; local UI exploration preserved on `design/human-ui` `1ecf632`).

## Continuation round 11 — Collaboration, Identity, Drift Telemetry, Version Time-Travel, Calendar & Embedded Cloud Mode on `nth`
- **Upgrade 1 (Vietnamese Speaker & Owner Identity Resolver):**
  - Added `_HONORIFIC_RE` and `_resolve_person_ref()` in `followthrough/apps/api/app/engine.py` (wired into `process_extraction()` for `item.owner_ref` and `patch.get("owner_id")`) to strip Vietnamese honorifics (`Anh`, `Chị`, `Bạn`, `Em`, `Cô`, `Chú`, `Bác`, `Sếp`, `@`) and match accented/folded names & aliases deterministically to a single unambiguous workspace `Person.id`.
- **Upgrade 2 (1-Click Persona Switcher, Independent Colleague Session Token & Live Multi-Tab Sync):**
  - Added `SwitchPersonInput` (`schemas.py`), `"role": person.role` in `session_payload()` (`auth.py`) and `/v1/people` (`main.py`), plus `POST /v1/session/switch-person` and `POST /v1/session/colleague-token` (`main.py`).
  - Added `switchPerson`, `issueColleagueToken`, and 4.5s visible-tab polling sync in `followthrough/apps/web/src/components/workspace.tsx`, plus `.persona-switcher` controls (`<select aria-label="Đổi góc nhìn thành viên">` and `Mã đồng nghiệp`) in `followthrough/apps/web/src/components/shell.tsx` (hidden on mobile <= 1000px in `globals.css`).
- **Upgrade 3 (Commitment Drift & Blocker Chain Telemetry):**
  - Extended `task_json()` in `followthrough/apps/api/app/serialize.py` with `deadline_changes`, `evidence_count`, `blocking_task_ids`, `drift_risk` (`high | medium | none`), and `drift_reasons`, plus `to_task` in `task_detail()`.
  - Surfaced `.drift-badge` and `evidence_count` on `followthrough/apps/web/src/components/task-card.tsx` and `.drift-alert-strip` on `followthrough/apps/web/src/app/page.tsx`.
- **Upgrade 4 (Interactive Version Time-Travel Inspector):**
  - Added `.version-timetravel` (`v1..vN`) and `.timetravel-banner` in `followthrough/apps/web/src/components/task-detail.tsx` to inspect historical task snapshots (`title`, `owner`, `due_date`, `status`, `actor`, `timestamp`) and linked verbatim quotes at any past version.
- **Upgrade 5 (RFC 5545 `.ics` Calendar Export):**
  - Added `GET /v1/calendar/ics` and `GET /v1/calendar.ics` in `followthrough/apps/api/app/main.py` emitting `text/calendar` events with canonical `UID`, `SEQUENCE`, `DTSTART`/`DTEND`, owner, and verbatim evidence quotes; updated `followthrough/apps/web/src/app/api/[...path]/route.ts` to preserve upstream `Content-Type` and `Content-Disposition`, and added `Tải lịch (.ics)` buttons in `followthrough/apps/web/src/app/page.tsx` and `followthrough/apps/web/src/app/tasks/page.tsx`.
- **Upgrade 6 (All-in-One Embedded Cloud Mode):**
  - Added `embed_workers: bool = False` in `followthrough/apps/api/app/config.py` and FastAPI `lifespan` in `followthrough/apps/api/app/main.py` to run `worker.run_once()` and `outbox_worker.run_once()` inside the API process when enabled, with `/ready` reporting `"embedded_active"`.
- **Actual Verification Commands & Results on `nth`:**
  - `python -m ruff check followthrough/apps/api/app followthrough/apps/api/tests` -> **All checks passed!**.
  - `$env:LLM_BASE_URL=""; $env:LLM_API_KEY=""; $env:LLM_MODEL=""; $env:TEST_DATABASE_URL="postgresql+psycopg://followthrough:localdev@127.0.0.1:5544/followthrough"; python -m pytest followthrough/apps/api/tests followthrough/connectors/tests -q` -> **123 passed, 1 warning in 11.65s** (includes 3 real Postgres tests in `test_postgres.py` plus 3 new tests in `test_engine_security.py`: `test_resolve_person_ref_handles_honorifics_and_folded_vietnamese`, `test_drift_risk_and_blocker_telemetry_computed_in_task_json`, `test_persona_switch_colleague_token_and_calendar_ics_endpoints`).
  - `npm --prefix followthrough/apps/web run typecheck` -> **PASS (0 errors)**.
  - `npm --prefix followthrough/apps/web run build` -> **PASS (Next.js 16.4.6 Turbopack, 12/12 routes compiled)**.
  - Note: Existing Docker stack containers were not rebuilt/re-smoked during this turn; rebuild `docker compose -f followthrough/compose.yaml up -d --build` if testing inside containers.

## Continuation round 9 — Engineering upgrades on branch `nth` (Backend reliability, latency, candidate shortlisting, stored conversation stream & trust UX)
- **Upgrade 1 (Deterministic Quote Span Anchor Repair & Vietnamese Relative Dates):**
  - Added `_repair_quote_span()` in `followthrough/apps/api/app/engine.py`: rescues off-by-N LLM character offsets or whitespace boundary drift while strictly enforcing `source.text[start:end] == quote` and rejecting ambiguous repeated quotes or tampered text.
  - Expanded `resolve_date()` in `followthrough/apps/api/app/extraction.py` to deterministically resolve `"ngày mốt"`, `"ngày kia"`, `"hôm qua"`, `"X ngày nữa/tới"`, and Vietnamese weekdays `"thứ hai..chủ nhật (này/tới/tuần tới)"` relative to `source.occurred_at` in `Asia/Ho_Chi_Minh`, while keeping ambiguous phrases (`"cuối tuần"`) unknown.
- **Upgrade 2 (Latency & Connection Pooling):**
  - Added 0ms trivial chitchat pre-filter `is_trivial_chitchat()` in `followthrough/apps/api/app/extraction.py` to short-circuit pure acknowledgements (`"Ok cảm ơn bạn nhé!"`, `"Đã nhận ạ"`) without invoking external LLM endpoints.
  - Added shared connection-pooled `httpx.Client` (`_http_client()`) and tightened `max_tokens` from `5000` to `1200`.
- **Upgrade 3 (Asymmetric Vietnamese Candidate Shortlisting):**
  - Replaced naive full-string `SequenceMatcher` in `candidates()` (`followthrough/apps/api/app/engine.py`) with `_candidate_score()` using asymmetric title token recall (accented + folded Vietnamese) plus owner/actor context and recency bonuses so tasks rank accurately inside long multi-topic meeting transcripts.
- **Upgrade 4 (Persisted Conversation Stream API & Capture UX):**
  - Added `GET /v1/sources` (`followthrough/apps/api/app/main.py` & `serialize.py`) returning workspace/project-scoped `SourceEvent` items with linked `Job` status and exact `Evidence` character spans (`char_start..char_end`).
  - Upgraded `followthrough/apps/web/src/app/capture/page.tsx` with the live persisted conversation stream panel (`02 · Luồng hội thoại đã lưu`), inline `<mark>` highlighting of extracted character spans, 1-click speaker pills (`Người nói nhanh`), automatic speaker prefix detection (`Tên: ...`), and 1-click sequential scenario auto-runner (`Chạy liên tiếp cả kịch bản`).
  - Upgraded `followthrough/apps/web/src/components/audio-capture.tsx` with an optional browser-native Vietnamese Web Speech API (`vi-VN`) dictation button (`Đọc giọng nói trình duyệt (vi-VN)`) while keeping existing `ASR_UNAVAILABLE` controls and consent gates intact.
- **Upgrade 5 (5-Stage Evidence Gate UI & Fintech VietQR Scenario):**
  - Upgraded `followthrough/apps/web/src/app/inbox/page.tsx` and `followthrough/apps/web/src/components/task-detail.tsx` with the 5-stage deterministic gate indicator (`1. READ → 2. PROVE → 3. ACT → 4. VERIFY → 5. WRITE`), Vietnamese reason code chips, manual lock indicators (`Khóa thủ công`), and exact `[char_start..char_end]` badges.
  - Added 5-step Fintech operations scenario `fintech-qr-settlement-incident` (*"Vận hành Fintech: Xử lý sự cố lệch đối soát VietQR"*) in `followthrough/fixtures/scenarios.json`.
- **Actual Verification Commands & Results on `nth`:**
  - Backend & Connectors test suite with real PostgreSQL (`TEST_DATABASE_URL="postgresql+psycopg://followthrough:localdev@127.0.0.1:5544/followthrough"`): `python -m pytest followthrough/apps/api/tests followthrough/connectors/tests -q` -> **118 passed, 1 warning in 11.42s**; `python -m ruff check followthrough/apps/api/app followthrough/apps/api/tests` -> **All checks passed!**.
  - Frontend typecheck & production build: `npm run typecheck && npm run build` in `followthrough/apps/web` -> **PASS (0 errors, 0 vulnerabilities, 12 routes compiled)**.
  - Real Docker stack rebuild & E2E verification (`docker compose -f followthrough/compose.yaml up -d --build`):
    - Live 5-step `fintech-qr-settlement-incident` HTTP/Worker/Postgres smoke test -> **PASS** (`canonical_id=1f1a9c8c-0a15-4a61-8bfc-2b6ab28e999e`, `version=5`, `due_date=2026-11-29`, `status=done`, `total_sources=5`, `evidence=5`).
    - Playwright E2E browser checks against running Docker stack (`http://127.0.0.1:3100`): `tests/hub.spec.ts` (5/5 desktop + mobile responsive route check), `tests/audio.spec.ts` (2/2 desktop), `tests/assistant.spec.ts` (3/3 desktop), `tests/session-import.spec.ts` (1/1 desktop) -> **12/12 PASS**.

## Continuation round 10 — 100-persona simulation upgrades & live 9router (`cx/gpt-6-luna`) integration on `nth`
- **Live Provider Verification (`9router` `cx/gpt-6-luna`):**
  - Configured local `followthrough/.env` (gitignored) with `LLM_BASE_URL=http://host.docker.internal:20128/v1`, `LLM_MODEL=cx/gpt-6-luna`, `LLM_OUTPUT_MODE=json_object`, `LLM_TIMEOUT_SECONDS=75`.
  - Fixed `accept_proposal()` in `followthrough/apps/api/app/engine.py` so human reviewers can approve `ASK_CLARIFICATION` proposals into canonical tasks instead of receiving `409 CLARIFICATION_REQUIRED`.
  - Upgraded `_parse_model_answer()` in `followthrough/apps/api/app/assistant.py` to rescue plain Vietnamese prose responses containing bracketed workspace task/evidence UUIDs (`【uuid】` / `[uuid]`) and retry JSON validation inside the attempt loop.
- **6 Practical Features from 100-Persona Simulation:**
  1. **Grounded Decision Persistence (`/decisions`):** Added `_ground_decision_span()` in `followthrough/apps/api/app/engine.py` to persist `extraction.decisions` into the `Decision` table with exact character-offset `Evidence` spans (`source.text[start:end] == quote`), rejecting ungrounded decision strings.
  2. **Live Meeting Transcript Archive (`/meetings`):** Upgraded `followthrough/apps/web/src/app/meetings/page.tsx` to display the stored meeting transcript archive (`provider === 'meeting'`) with inline `<mark>` commitment highlights.
  3. **Self-Serve Team Members & Projects (`POST /v1/people`, `POST /v1/projects`):** Added endpoints in `followthrough/apps/api/app/main.py` and UI forms in `followthrough/apps/web/src/app/projects/page.tsx` plus inline `+ Thêm người` in `followthrough/apps/web/src/app/capture/page.tsx`.
  4. **Zalo / Google Meet Chat Format Cleaner:** Added `normalizeChatLog()` (`Làm sạch định dạng chat (Zalo/Meet)`) in `followthrough/apps/web/src/app/capture/page.tsx`.
  5. **Batch Proposal Approval & 1-Click Task Progress:** Added `Duyệt nhanh tất cả` in `followthrough/apps/web/src/app/inbox/page.tsx` and 1-click `Bắt đầu làm` status transition in `followthrough/apps/web/src/components/task-detail.tsx`.
  6. **1-Click Shareable Zalo/Slack Digest (`Sao chép bản chốt (Zalo/Slack)`):** Added formatted Vietnamese digest builder and clipboard/preview box in `followthrough/apps/web/src/app/page.tsx` and `followthrough/apps/web/src/app/tasks/page.tsx`.

## Product-intelligence phase — user authorized live provider and periodic private pushes
2026-11-27 user supplied local OpenAI-compatible provider/model and authorized use. Key stored only ignoredfollowthrough/.env0600, never inGit/frontend/docs; user warned chat-exposedkeyshouldrotate. Actualmodelcatalog200/modelpresent. json_schema extractiontimedout30s twice; json_object empiricallyworks19–31s. Addedexplicit LLM_OUTPUT_MODE andbounded75s inference/longerjoblease. Dockerbridge→hostTCPtimedout; Linuxlocal-only hostnetworkoverride fixes route withoutfirewall/publicexposure. API/webbindloopback.
Actualnewcustom(nonfixture)3-eventliveAI smokePASS: taskUUID10c9063c-876c-47b5-ba19-611dda5383a0, CREATEdue2026-11-30(version1,reviewed), explicitPATCHdue2026-12-01(version2,automatic), repeatLINK(version3,automatic),3evidence. Latencies19.70/30.76/27.66sec. Initialrunfaileddatephrase 'trước ngày' -> parserfixedfromactualbugandrerunpassed. Evidenceevaluation/live_smoke.json; NOT150eventbenchmark.
Actualgroundedassistant serviceLIVE_AI answerednewdeadline01Decwithcanonicaltask+exactevidencecitations24.07sec; first30sectimeoutfixedbounded75. Rawproviderprose onlysyntheticcontent, secretsneverlogged. UIassistantbuilt+6mocksPASS; audioroute+UIaddedwithASRindependentcredentialsabsent,5backendmocktests+4UImocksPASS(noactualaudio). AutomationworkeroptinTrelloperiodicpull>=60s+Slackjobresultnotificationsimplemented6offlinechecks, noliveSlack/Trellotokensyet. Fullbuild/realbrowserregressionandmilestonepushnext. No newarchitecture rewrite.

## Continuation round7 — unified intelligence regression and capability correction
Actualfullbackendrunwithproviderkeysblanked(noexternalcalls)andTEST_DATABASE_URL:81passed,1Starlettedeprecationwarning,5.70sec,includes3realPostgrestests;workerstopped/restored. Thisreplacesprevious78pass/3deselectedcountforcurrentfullsuite. FEATURE_MATRIXupdatedtoreflectactualLIVE_AIcreate/update/linkandassistantHTTP,implementedbutunverifiedliveASR/Slack/Trelloautomation. No extracredentials/publicdeploymentassumed. Privatepushauthorizedpercompletedmilestone;firstlivecheckpointde2a68bverifiedonprivateorigin.

## Continuation round8 — actual user-visible live assistant
Addedopt-inFT_LIVE_TESTS=1 browseracceptance,defaultskiptoavoidunintendedmodelcalls. Actualproductiondesktopbrowserrun1/1PASS9.4sec:creatednewfictionalmanualtask,useraskeddeadlineinUI,realmodelHTTP200LIVE_AI,citationmatchedactualtaskID,datecorrect,answerrenderedandscreenshotcaptured. NoAPIroutesmockedinthislivecheck. Defaultlegacy'AIabsence'UItestnowexplicitlysimulates503ratherthanassumingconfiguredmodelunavailable;errorrecoverymocksnotlivequalityproof. Sourcepackage129reviewedfilesaftertestaddition. Stillnot150eventAIbenchmarkorSlack/Trello/publicdeploy.

## Current verified local product
- VietnameseNext.jsHub:Today,InboxAI,Tasks/board/dateview,Projects,Meetings/transcriptcapture,Decisions,Integrations,Settings. CookieproxyHttpOnly+SameSite/Secureprod; isolateddemoandprivateexisting-tokenimport.
- FastAPI+SQLAlchemy+PostgreSQL16.16canonicalUUIDtasks,exactevidence,versions/history,manualfieldlocks,review/reject/undo,anchoreddates,tenantisolation.
- DurableSQLjobsleasefencing/retry,sourceidempotency,event/worker→proposal→mutation. Transactionaltask/history/outbox. SeparateTrellosinkwriteintentcommittedbeforeI/O,unknown/crashedwrite→reconciliationnotblindcreate,stablemapping+marker.
- SlackrawHMACtimestampadapter+sharedrealbridgewithchannel/useridentityenrollment,operatorresourcegrant,commands/shortcut/actions. Trelloreadhandshake,authorizedcreate/updateadapter,configuredDonepull. Implemented/testedwithofflinefakeHTTP; liveexternalstatusNOTverified.
- OperatorprivateworkspaceprovisionrequiresAPP_SECRET>=32andX-Operator-Token. Publicdemo cannotbindglobaltokens; providerresourceuniqueDBbinding.
- LiveAIcustominputUNAVAILABLE(no keys),manualCRUDworks. Exactcontrolled7event/3scenariosDEMO_FIXTURE,explicitlynotLLM. AudioASR/mic unavailable; transcriptalternativeimplemented.

## Running stack
`docker compose -f followthrough/compose.yaml ps`: APIhealthy,DBhealthy,worker/sinkrunning,web3100. CurrentAPIimage2e197d673448/webcfed43ae2cde. Hubhttp://127.0.0.1:3100,APIhttp://127.0.0.1:8100/docs,DB5544. Boundloopbackonly. OldBEFORE3000/8000containersstoppedNov27,novolumesdeleted. RootMakefile/README/CI nowtargetFOLLOWTHROUGH,notlegacypipeline.
Worker/sinkare notHTTPservices; inheritedHTTPhealthcheckcausedinitialup--waitfailure,disabledandrecreated. ActualprocessingverifiedbyHTTPfiveeventsmoke,notunverifiedheartbeat. Localtestquota60via/tmp/followthrough-e2e-quota.yaml override,productiondefault10; restorebasecomposebeforeexternaloperation.

## Actual checks completed
-58backendtestsPASS(3realPostgres,55isolatedunit/realbridge/fakeadapter),1Starlettedeprecationwarning. PostgreSQLtestworkerstop/restored, nodrops.
-29connectorofflinecontracttestsPASS3.81s; realSlackrouter/realSlackBridge11testswithinbackendcount.
-12/12productionDockerPlaywrightPASSdesktop1440/mobile360; oneUUIDall5steps,5evidence/history,review/undo,reject,stale409,crossworkspace404,Origin403,HttpOnlysession/import,customAIabsencehonest.
-Privateworkspace actualtokenimportchecked synthetic=false againstAPI/web,tokenneverprintedandtestsessionrevoked.
-ActualHTTP/Postgres/workerlifecycleCREATE/datePATCH/LINK/blockedPATCH/COMPLETEkeepsUUIDandversions1..5,5evidence; replayidempotent,date29Nov,undo.
-Ruff/typecheck/buildclean,frontendaudit0,exactbackenddependency-audit0knownfindings(localunpublishedpackagesnotonPyPI).
-Measuredevaluation7/7operationmatches7/7groundedeventsfromexactfixtureprovider; NOTsemanticAIbenchmark/B0B1B2notrun. Resultsfollowthrough/evaluation/.
-SeparateauditscaughtandfixedSlackJSONactionmismatch,commandfallthrough,remote-writecrashdurability,tenantresourcegrant,pullrevisionbaselineanddelete/reviewlockordering. SeeTEST_REPORTforresiduals.

## External prerequisites not supplied
LLM_BASE_URL/KEY/MODEL,Slacksigningsecret/bottokenandworkspaceinstall,Trellosandboxkeys/writeauthorization,ASRprovider,publiccloudaccount/explicitpublicationauthorization. No internalDSHcredentialdiscovery,nomoney/publicdeploy/newpushattempted. PublicURL/liveAI/liveSlack/Trello gates remainOPEN; do notsaywholecontestP0done. OfficialcontestpageHTTP200onlynavigationextracted,supplieddeadline03Decnotindependentlyconfirmed.

## Knownlimits
Dateparserboundedmai/homnay/DDMM/ISO; ambiguousdatekeptunknown. Lexicalshortlist+modelrelationnotembeddings. Clarificationreview/manualcorrectionnotfullconversation. Ungroundeddecisionstringsnotstored. NoASR/meetingbot. TrelloreadbeforePUTnotatomicCAS; persistentreconciliationneedsoperatorresolution. Publicedgequotas/retention/backups/operatorsecretsrequired. RealLLMbenchmark120–200casesnotbuiltorclaimed. NoMP4recording.

## Continuation round4 — safe deployment preflight
Added app.preflight read-only local DB/migration/content-freequeue diagnostics plus2passing tests; zeroexternalrequests, no secretvaluesprinted. Executedactualpreflight: DBtrue/all3migrationspresent/74succeededjobs,LLMfalse/operatorsecretfalse/Slackfalse/Trellofalse/HTTPSfalse. local_prerequisites_ready=true butlive_release_prerequisites_ready=false andexternalstatusesNOT_TESTED. This confirms externalprerequisitesstillmissing,notcompletedrelease. Sourcepackage113reviewedfilesafteraddition. Noapproute/domainbehaviorchanged; existingDockerbuildstillpreviousverifiedruntime untiloperatorrebuild.

## Continuation round5 — consolidated regression evidence
RanentireactualbackendwithTEST_DATABASE_URLandworkerstop/restoration:60passed,1dependencydeprecationwarning,9.24s. Thisisnowonesuiteincludingpreflighttests,notarithmeticadditionofseparateruns. Three testsuseactualPostgres;remaining57isolatedtests. NoexternalLLM/Slack/Trellorequestsorpublicdeploymentperformed. Existingmissingcredentials/operatorauthorityobservedround4stillnotprovided.

## Continuation round6 — persistent external completion prerequisite
Read-only actualpreflightrechecked:localDBandall3migrationsready,76succeededjobs,LLMfalse/Slackfalse/Trellofalse/operatorsecretfalse/publicHTTPSfalse;zeroexternalrequests. SameblockingconditionspersistedthroughFOLLOWTHROUGHrounds4,5,6withoutnewownercredentialsorcloudauthorization. Localcode/testing/releaseevidencecompletewithinreportedlimits; noamountoffixturetestsestablisheslivecustomAI,realSlack/TrellosandboxorindependentpublicURL. Goalblockedontheseexternalinputs,notmarkedcomplete. Nextactionrequiresownerconfiguration/permission,notextraoptionalcodeorcredentialsdiscovery.

## Next runnable task
Reviewedcurrent-productsourcepackage+actualA4guide/10slidepitchdraft/screenshots/storyboardgenerated; nolegacyBEFOREpipelineassetsincluded. Fail-closedsecret scan/ZIPintegrityandlocalcheckpointverifiedafterfinaldocs. Then ownermustconfigureactualLLMsecurelyandprovideauthorizedSlack/Trellosandbox/cloudtarget. Runlivecustominput,oneactualSlackmessageandTrellocreate/update/pull,thenverifypublicHTTPSURLbeforecontest-readyclaim. No optionalnewfeatureworkneededtofakeexternalcompletion.
