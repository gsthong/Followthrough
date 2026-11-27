# FOLLOWTHROUGH capability truth table —2026-11-27 live milestone

| Capability | Actual status | Evidence / remaining gate |
|---|---|---|
| Canonical PostgreSQL tasks/session auth | verified locally | Actual DB migrations, same-ID HTTP lifecycle and tenant tests |
| Vietnamese Hub/manual CRUD/review/undo | verified locally |12production-browser checks desktop/mobile |
| Custom LLM extraction | **live verified locally** |3nonfixture fictional messages through realmodel/API/worker:CREATE→datePATCH→LINKsameUUID,3evidence;19.70/30.76/27.66sec;firstCREATEreviewed,changesautomatic |
| Grounded workspace assistant | **live HTTP verified** | ActualAPI200,25.64sec,correctdeadline01Dec with task/evidencecitations; not generalizationbenchmark |
| Assistant UI | implemented/mocked-browser verified |6simulateddesktop/mobilechecks consent/citations/draft/error/stale-response; liveAPIverifiedseparately |
| Audio upload/native mic UI | implemented, ASR live blocked |15MiBupload/nativeconsent/stop/cleanup,editabletranscript;5backend+4UImocks, noASRcredentials/norecordingtest |
| Shared web/Slack engine | implemented + offline verified | Realrouter/realbridgeDBtests; actualSlackinstall/eventNOTRUN |
| Slack result feedback | implemented opt-in, fake verified |notify_results=true, durableat-most-oncedeliveryintent,IDs/minimalfeedback; noSlacktokenlive |
| Trello create/update/reconcile | implemented/offline verified |29connectorcontracts+DBsinkrecovery; actualcardnotcreated |
| Automatic Trello completion pull | implemented opt-in, fake verified |auto_pull=true,interval>=60s,persistedlastattempt; samecanonicalcompletionengine; noTrellotokenslive |
| Durable jobs/outbox/crash fences | verified locally | Postgresclaims,leasefences,transactionalhistory,outboxunknownwrite→reconciliation |
| Exact sample replay | simulated extractor, real DB | ExplicitDEMO_FIXTURE, separatefromlive3-eventsmoke |
| Private workspace session import | verified locally | TrueprivateDBtenant→APIvalidation→HttpOnlycookie |
| Transcript text import | verified locally |txt/md/vtt/srtreview,notautomaticmeetingcapture |
| Decisions/Meet/Calendar/embeddings | partial/planned | Ungroundeddecisionstringsnotstored; noMeetbot/Calendar/embeddingclaim |
| Evaluation | fixture regression + live smoke |7fixtureevents,3liveevents,oneassistantquestion;not150independentcasesorB0/B1/B2benchmark |
| Public deployment | externally blocked | Localhostonly; needauthorizedcloud/HTTPS/actualexternalnetworkverification |
| Private source repository | pushed verified |gsthong/momebeoprivate,followthroughde2a68b;secret-scannedkeynottracked |
