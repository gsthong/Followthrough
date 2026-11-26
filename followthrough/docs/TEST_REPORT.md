# FOLLOWTHROUGH observed test report

Updated2026-11-26. BEFORE testresultsarelegacyandnotcounted.

## Observed commands
- Fullauthoritativespec265linesread, SHA256verified3ffad8f86845b656d6ec4bd0cdd58f0fa8c1d78d62eb4e11787430923a8a96cb.
- DedicatedPostgres16.16 `docker compose up -d --wait db` passed; SQL SELECTcurrent_database/version verifiedDBfollowthrough. No existingvolumesdeleted.
- Backend `uv sync --python3.12`, real`python -m app.migrate` migration0001verified; authenticated actualHTTPdemo sessionreturnedtoken+syntheticworkspace and3storedtasks. No modelrequest.
- Backendowner initialactual24tests passed (21isolatedSQLite/inprocess/fakeprovider+3realPostgresconcurrency),1Starlettedeprecationwarning. Expandedgrounding/tenant/enginechecksunderway; not finalcount.
- Connectors `uv run --python3.12 --group dev pytest -q`:29passed, compile/importclean. FakeHTTP/ASGIonly; officialSlack/TrellodocsGETchecked, no signedSlackliveevent/noactualTrellowrite.

## Tests pending
- Fullcanonical5stepactualHTTPdurableworker acceptance, oneUUID/lifecycle/evidence/replay/stale/undo.
- Fullfrontendproductiontypecheck/build anddesktop/mobilebrowserflow.
- IntegratedSlackbridgeandTrellooutboxworkerDBtests, credentialflowandpublicdemocannotbindoperatorcredentials.
- Provider/liveAI: blockedconfiguration; no customfakeAIclaim.
- Slack/Trello sandboxliveinstall/create/update/pull: blockedcredentialsandpermission.
- Publiccloud/independentbrowsernetworkURL: notdeployed.
- ASRrecording: no providerconfig, transcriptalternativeonly.
- Benchmarkpipeline notrunyet; fixtures authoredindependently, no inventedmetrics.

## Known operational caveats
Currentonlydemo sessions; realworkspaceoperatorbootstrap beingadded. Publicsyntheticdemo must notbindglobalprovidercredentials. PerprocessquotasneedpublicedgeprotectionandstrongAPP_SECRET. RemoteTrelloAPIread-before-writecannotprovideatomicCAS; adapterreportsconflictsbutremainingraceexists. Unknownremotecreate outcome remainsreconciliation, neverblindcreateagain. FixturemodecontrolledexplicitDEMO_FIXTURE, notrealLLM.
