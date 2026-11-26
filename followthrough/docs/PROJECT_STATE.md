# FOLLOWTHROUGH project state

Updated2026-11-26 Asia/Ho_Chi_Minh. Principal owner lead. New product replaces BEFORE pipeline; full265line54,726-byte master spec read. Original source copied verbatim and checksum verified3ffad8f86845b656d6ec4bd0cdd58f0fa8c1d78d62eb4e11787430923a8a96cb.

## Reality check / recovery
Repo /home/hexx/momebeo initially clean master tracking origin/master privateGitHub gsthong/momebeo. BEFORE commitc684bd5 preserved branch archive/before; active branch followthrough. Oldcontainers3000/8000 still running untilcutover; not FOLLOWTHROUGH. No volumes deleted. New product isolated in followthrough/; root entrypoints updated only after runnablethin slice.
Node26.13.0,uv0.13.7,Docker29.9.3 daemon available; PostgreSQL16 image cached. Python3.12 availableuv. AgentTeams actually present, backend/frontend resumed plus new integrationsteammate.
All checked environment credentials absent: DATABASE_URL,APP_SECRET,LLM_BASE_URL/KEY/MODEL,SLACK_SIGNING_SECRET/BOT_TOKEN,TRELLO_API_KEY/TOKEN,ASR_API_KEY. Projectdotenv filenames may be inspected but secret values never printed; internalDSH credentials not reused. Missingexternalkeys do not block localpersistentengine/UI/tests.

## Ownership / currenttasks
- backend-engineer task4 followthrough/apps/api/: SQLAlchemyPostgres,API+domain+LLMprovider,canonical lifecycle,worker/jobs/outbox,tests.
- frontend-engineer task5 followthrough/apps/web/: Vietnamesehub,secureHttpOnlyproxy,fixtureflow,manualCRUD/review/undo,productionbuild/browserchecks.
- integrations-engineer task6 followthrough/connectors/: verifiedSlack/TrelloHTTPadapters+bridgefactory,manifest,contracttests.
- lead owns fixtures,rootinfra/docs,evaluation,integrationandrelease. Contract followthrough/docs/IMPLEMENTATION_CONTRACT.md fixed.

## Gates
Recon complete. Implementation underway; no FOLLOWTHROUGH app/test/deployment claims yet. P0first: text/transcript→durablesource/job→groundedproposal→canonicaltask→review/history→sameIDupdate/link→outbox. Bothsurfaces share engine/database. DefaultAIwithoutcredentials unavailable forcustominput; exactcontrolledsample scenario explicitlyDEMO_FIXTURE. Manualtasksusableoffline. SQLiteisolatedtestsonly,Postgresrealrun.

## External boundaries
No new public deployment/push/spending/recording authorized by current rebuild request. Previous privateGitHub push was BEFORE; do not silently publish newbranch. LiveLLM/Slack/Trello/ASR and publiccloud require ownerconfiguration/authority. Connectorcode+fakecontracttests notliveintegration. Publicdemo mustisolatetenant/privatecontent. Contestcutoff/currentrules notyetverified.

## Milestone1 — actual persistence and adapter contracts
Postgres16.16 livehealthy5544 dedicatedDB; migration0001/0002implemented. Actual API8100started managedleadjob, syntheticdemo session+3persistedtasksverifiedviaHTTP. WorkerstartedthenstoppedforrealPGconcurrencytests (notcurrentlyrunning). APIprocesswillrestartaftersourcehandoff. Backendowner24testsinitialpass (21SQLite/fake+3realPG),expandedtestsunderway. Connectors29offlineHTTP/ASGItests pass, officialdocschecked; no liveSlack/Trelloclaim. Frontendcodepersistedhub/capture/proposals/manualboard,buildpending.
Lead reservedintegration_bridge.py/outbox_worker.py/trello_routes.py/operator_routes.py+test_integrations_bridge.py byexplicitbackendhandoff. Thesewirepersistentmapping/enrollment/verifiedsignatureadapter/canonicalengine/outbox, publicdemoexternalbindingforbidden, realtenantbootstraprequiresstrongoperatorsecret. Integrationtestsandmainwiringpending. No credentials/costs/publicwritesused.

## Next runnable action
Backendhandoffmain/workerafterscopedtests, leadaddsconnectorlocaldependency+routes/sinkworkerhook, runmigrationrestartAPI+workerandactualHTTPcanonicalsmoke. Frontendbuildthenrealbrowserjourney. Finalcheckpointupdatesactualresults,notplans.
