# Submission integration and deployment — 2026-12-03

## Decision
Preserve all contributor PR11–14 history/UI. Review on integration/submission-final, run deterministic suites and real meeting acceptance, then merge one integration PR into followthrough. Do not auto-merge red historical branch checks; latest integration must have passing checks. Keep master/BEFORE recovery untouched. No destructive DB resets or secret copies to Git.

## Reproduced blockers fixed
- Invite tests leaked shared rate-limit history across TestClients; clear only test state, retain production quotas. Actual GitHub failed CI matched four429 failures.
- Overlap chunk dedup merged distinct same-title tasks with different owner/deadline. Include assignment identity; offline two-task regression preserved.
- Transcript chunk cap silently dropped tail. Reject explicit TRANSCRIPT_CHUNK_LIMIT before model calls; worker terminal no repeated paid retries.
- Worker lease now>=210s for bounded180s transcript extraction, preventing overlapping worker reclaim.
- Slack durable mutation ACK before UI message refresh; stale repeat review gets truthful ACK instead of endless replay.
- OCR sync HTTP moved off event loop; stream output128KiB and bounded35s provider wait.
- Personal rejoin code cleared on scope/logout and stale async results blocked after refresh.
- Provider timeout/unavailable errors categorized safely, no raw provider/body logs.

## Actual evidence
Backend reviewer isolated224passed4PGdeselected1warning22.75s before final provider categorization. Connectors76passed3.81s. ActualCPUASRuploadHTTP2004.18swithpublicEnglishsample, notVietnameseaccuracybenchmark. RealLLMisolatedextraction2items37.33s; extraction+canonicalprocess2tasks2proposals59.19s. Earlierfullasyncmeetingjob3attemptsfailed/unfinished, nothidden; runtimegate mustrerunafterboundedfixes.

## Deployment method
1.Freeze source commit, fullPostgres+browser+meetingacceptance. Ask active teammate to stop concurrent deployment, not their running apps.
2.Read-onlyinventory VPS/current release, compose config, resource/disk, model/ASRhealth. Existingactualcurrent /opt/followthrough-releases/d82bdb0, all sevencontainersrunning, publicready200 verifiedDec3afternoon.
3.Create timestamped backup of PostgreSQL and0600env and previous image tags. Never print credentials/secret URLs or move/delete volumes.
4.Stage gitarchive of verifiedcommit to a new release directory; copy existingserverenv privately. Rebuild affectedapi/web, apply additive migrations, recreate onlyFOLLOWTHROUGH services. No router/service replacement or paidresourcecreation.
5.VerifyHTTPS readiness, join/memberpermissions, live source/meeting→multiple tasks/evidence→review, Trelloonecard-perUUID, same-threadSlackfeedback. Calendar remainssetup_requiredunlessactualGoogleconsent/eventreadverified.
6.OnP0failure restorepreviousimages/releasepointer; migratedDBrestoreonlywithownerapprovalwhennecessary. No silent claim deploydonebeforeexternalchecks.

## Judge access
UseJUDGE_SLACK_GUIDE.md. One showcaseproject/channel, judges ordinarymembers, noAPIkeys/operatorsecret/privateSSHkey. Supplyjoincode/linkprivatelyandSlackguestinvitationorhostscreen-sharefallback. NativeSlackaccept/rejectsupported; editfallbackHubexplicit. KeepanindependentHubtrialpathforjudgeswithoutSlackaccount. Judge usesrealtranscriptorpublicaudio, notfakeconnectorUI. Do notreuseproductionHRdata.

## Boundaries
OAuthCalendarconsent, realDiscordinstallation, externalbenchmarkindependence andcloudprovideravailabilityareseparategates. Contributorbenchmarkreportischecked-in authored120eventevaluationwith70%operationaccuracy, notuniversal100%safetyguarantee. No newdashboard/featuresrequiredtoday; focusrunningworkflow+guide.
