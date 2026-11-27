# FOLLOWTHROUGH observed verification — 2026-11-27

BEFORE results are legacy and not counted. No live model, Slack install, Trello sandbox write or public deployment is claimed.

## Live product-intelligence milestone —2026-11-27
Ownerprovidedauthorizedlocalmodelendpoint/model; keykeptignoredserverdotenv0600 andnevercopiedintoreport/Git. Actualcatalog200/modelpresent. Schema-mode extractiontimedouttwice; configuredconstrainedjson_objectempiricallyworks. DockerbridgecannotreachhostproviderTCP; loopback-onlyLinuxhostnetworkoverridefixedwithoutfirewall/publicexposure.
Actual3newnonfixturemessages throughAPI/Postgres/worker/model: sameUUID10c9063c-876c-47b5-ba19-611dda5383a0; CREATEdue30Nov(version1,reviewed),PATCHdue01Dec(version2,automatic),repeatLINK(version3,automatic),3evidence.19.70/30.76/27.66secondsobserved. Firstattemptrevealed 'trước ngày' parserbug, fixedandrerunpassed; nofailedresultshidden. Stored evaluation/live_smoke.json, not150eventbenchmark/generalizationproof.
Livegroundedassistantmoduleanswereddeadline01Decwithtask/evidencecitations24.07sec, actualmodelnotfake. Initial30sectimeoutexposedproviderlatency,bounded75srouteconfigured; HTTP/UIchecknext. Assistant9offlinecases,ASR5mockcases,automation6offlinecasesadded; deterministiccurrentbackend78passed/3PGdeselected. ASRcredentialsabsent: noactualtranscriptionclaim. AssistantUImocks6/6andaudioUImocks4/4passed; notliveproviderbrowserproof.

## Unified post-live regression
`LLM_API_KEY= LLM_MODEL= LLM_BASE_URL= LLM_OUTPUT_MODE=json_schema TEST_DATABASE_URL=... uv run pytest -q` returned **81passed**,1deprecationwarning,5.70sec. Includes3actualPostgrestestsand78isolated/mockedtests; no liveprovidercallsduringregression. Workerstop/restored. DeployedassistantactualHTTP200 answereddeadlinewithvalidtask/evidencecitations25.64sec. Newassistant/audioUIsuite10/10simulatedchecks passed18.6sec onDocker3100; distinguishfrom12coreactualAPIbrowserchecks.

## Real live assistant browser acceptance
`FT_LIVE_TESTS=1 PLAYWRIGHT_BASE_URL=http://127.0.0.1:3100 npx playwright test tests/live-assistant.spec.ts --project=desktop`:1passed9.4sec,actualmodelcall,noAPIintercepts. Newfictionalmanualtask→questiononUI→real200LIVE_AI→validatedtaskcitation+correctdate→renderedanswer. Defaultsuite skips thiscaseunlessexplicitlyenabled. OldcustomAIabsenceUIcasenowexplicit503simulationtoavoidunexpectedrealmodelcallsafterconfiguration.

## Actual results
| Command/check | Observed result | Scope |
|---|---|---|
| API `TEST_DATABASE_URL=... uv run pytest -q` | **60 passed**,1deprecation warning,9.24s | Fullsuite rerun includes2newpreflighttests plus3realPostgres tests;57isolatedunit/inprocess/faketransport tests. Worker stopped for global-queue concurrency tests then restored. |
| API Ruff check/format | PASS | Actual current app/tests, not merelyplanned. |
| Connectors `uv run --group dev pytest -q` | **29 passed**,3.81s | Offline fakeHTTP/ASGI contracts, not liveSlack/Trello. |
| Lead production `PLAYWRIGHT_BASE_URL=http://127.0.0.1:3100 npm run test:e2e` | **12/12 passed** | Actual DockerAPI/Postgres/worker/Nextweb, desktop1440/mobile360. FixtureAI explicitlyDEMO_FIXTURE. |
| Real HTTP lifecycle smoke | PASS | FiveeventsoneUUID,versions1..5,5evidence;date29Nov,blocked→reviewedcomplete,replayidempotency,otherworkspace404,stale409andundo. |
| True private workspace import check | PASS | Directlycreatedemptyprivateverificationtenant,testsession5min;actualwebvalidatedtokenviaAPI,synthetic=false,HttpOnlycookie,tokenabsentresponse;sessionrevokedaftertest. Not externalSSO. |
| Dockerbuild/currentAPI2e197d673448 + webcfed43ae2cde | PASS | Nonrootruntime,Postgresmigrations0001/0002/0003, APIhealthy. Worker/sink are nonHTTPservices with inheritedHTTPhealthcheckdisabled. |
| `docker compose up -d --wait` | PASS afterfix | Original failedwait caused worker/sink inheritingAPIlocalhost8100healthcheck, corrected/recreated. Workerprocessingprovenbyactualsmoke, notfakeheartbeat. |
| Frontendtypecheck/build/npm audit | PASS,0knownvulnerabilities | Owneractualbuild andleadDockerbuild; auditregistrycoverageonly. |
| Exact installed backend pip-audit | PASS,0knownvulnerabilities | Localunpublishedproject/packages skippedbyPyPI; no suppressions. |
| Measuredsamplelifecycleevaluation |7/7expectedoperations,7/7groundedevents | Only7exactauthoredfixtureevents/3scenarios. NOTAIaccuracy/notindependentbenchmark, B0/B1/B2notrun. |

## Integration audit repairs verified
- RealSlackrouter+realDBbridge tests11passed: generatedBlockKitJSONpayloadnowparsedproperlywithUUID/version, accept/rejectsamecanonicalproposal; mine/todayfiltersandhelp/synchonestroute. No realSlackAPI event consumed.
- Removalpending/retry/running tests scrubsource/evidence,rejectpendingproposal,fencejob; removed/unavailableevidencecannotauthorizeaccept. Workspace-firstlockorder now used forHTTP/Slackreview,deletionandworkerfinalization; SQLite tests do notprovedeploymentdeadlockabsence.
- Sinkrecovery tests6cases plus4existingoutboxtests pass: writeintent/lease committedbeforeawait, separateDBsessionobservesrunning; simulatedBaseExceptioncrashthenexpiredleasebecomesreconciliation; latercanonicalversioncannotblindretrycreate; idle/read-onlytenantdoesnotstarveanothereligibleconnection.
- Trellopullhumanedit retainslast-syncedrevision/description; no read-only'blessing'ofremotechangesbeforelaterwrite. ProviderhasnoatomicCAS; read-before-PUTrace remainsdisclosed.
- Publicdemo cannotbindoperatorglobalcredentials. Privateconnectorconnectrequiresoperatorresourcegrantandverifiedreadhandshake; provider+externalresourceglobaluniquenessmigrationpreventsconcurrentcross-tenantclaims.

## Initial failures not hidden
- FirstUIrun optionalmissingroutes404, resolvedbydeployingcompletebackend; finalfrontenddoesnotmaskmissingAPIasemptydata.
- Initialfullbrowserquota429 under10sessions/min: test-onlyboundedoverride60used; productiondefault10retained.
- Initialsinkasyncpytestwithoutplugin failed2tests; switchedstdlibasyncio.run, no dependencyneeded.
- IntegratedSlackgeneratedbuttons usedJSONbutbridgetreatedvalueasUUID; fixedandrealbridgecontracttestsnowpass.
- Initialworker/sinkinheritedHTTPhealthcheckunhealthy; productionComposecorrected,no false healthyclaimfromprocessonly.

## Release artifacts
Generated actual one-page A4guide and10-slidepitchdraft from currentproduct results, plus actualHub/mobile screenshots and honest video storyboard (notMP4). Explicit111-fileFOLLOWTHROUGH-only source manifest excludes legacyBEFOREassets, dotenv, dependencies/buildcaches/privateDB. Gitleaks scan ofexact staged release bytes returned0findings; ZIPintegrity verified. No publicationperformed. CIentrypointsreplacedwithnewPostgres/backend/browsergates; no remoteCIexecutionclaimed.

## Remaining external and product limitations
NoLLMkeys/model/baseURL; customAIreturns503honestly, manualCRUDworks. Fixedfixturemodeonlyexactsyntheticinput, neverarbitrarycustomtext. No liveSlackworkspaceorTrellotokenwrite/actualpublicURL. AudioASR/recording/meetingbot unavailable; transcriptpaste/importsupported. Semanticretrievallexicalshortlist+LLMrelation, noembeddingsclaim. Clarificationcurrentlyreview/manualcorrectionflow, notfullclarificationconversation. Modeldecisionstringsnotstoredwithoutgrounding; decisionsmayempty. Real120–200caseLLMbenchmarkandbaselinesnotrun, noreal-worldgeneralization/time-savingsclaim. CIupdatedlocallybutnoremoteCIsuccessclaimed. SourcepackageandPDFdraftsnotcontestsubmission; MP4notrecorded.
