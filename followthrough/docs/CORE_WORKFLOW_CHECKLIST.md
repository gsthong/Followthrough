# Core workflow acceptance checklist

A component existing is not the same as end-to-end product completion. Current core is one canonical lifecycle; platform live gates remain conditional.

| Stage | Real implementation | Acceptance / honest ceiling |
|---|---|---|
| Capture | Hub/transcript, official Slack/Telegram/Discord adapters | Consent and enrolledtenant/source; no universalprivateinboxaccess |
| Normalize | SourceEvent actor/provider/time/revision/hash | Retryunique; partialeditnotfabricated |
| Memory | Scopedpriorproject/threadsources + taskhistory | Currentquotevalidations; liveBCD→TEFsameID historicalacceptance |
| Extract | AuthorizedstructuredLLM + boundeddate/identity | Livecustomsmokealreadyverified; independent150eventbenchmarknotcomplete |
| Review | Pendingproposal/version/manualfieldlocks/owner-admin | Ambiguity/conflictsnotautoexecuted,decisionnegationpreserved |
| Commit | CanonicalUUIDTask+Evidence+TaskEvent+Outbox | Atomicmutation/history, optimisticversion409,undo |
| Execute | Dependencyread/edit graph,blockedchains,readyorder | Deterministicheurstic,notfree-timeoptimization |
| Coordinate | Actualoverdue/missingowner/due/drift/conflictbrief | Followupdraftsnotautosentbymerelyviewing |
| Sync | Trellosink/pull+opt-inSlackfeedback;otherprovidersscoped | Missingtokensmeanimplemented/unverified,notconnected |
| Deliver | Sourceminutes/projecthandoverMarkdown+JSON/ICS | Confirmedtasksvspendingseparate,quoteprovenance |
| Recover | Durableleases/retries/reconciliation/undo | Unknownremoteoutcomenoblindduplicatewrite |
| Operate | Docker/CI/preflight/tests/scannedrelease/PRs | AWSdeferred; newerlocalchangesnotpublicdeployclaim |

## New graph read/write path
GET/v1/projects/{id}/graph;POST/v1/tasks/{id}/dependencies with expected_version+depends_on_task_id;DELETE/v1/tasks/{id}/dependencies/{prerequisite}?expected_version=N. Addedgecreateshistoryversion;self/cycle/crossscope/staleblocked. Graphviewdoesnotmutatetasks. Doneprerequnlocksdependentreadiness, cancelledrequiresreview.

## Evidence before ready
Backendfull141passedincluding4realPostgres(2026-11-29),noexternalinference; newgraph/dependency6checks. ActualAPIgraphsmokePASStwofreshmanualtasks,dependencyblockedbefore/prerequisitedone→readyafter,auditpreserved. NativeSVGUIwithlistfallbackbuild/tscPASS;simulated4checksPASS;latestactualbrowserdependencyflowpendingfinalrun. No'mostoptimalgraph'claimwithoutmeasuredobjective/capacity/durations.

## Open full-product gates
InstalledliveSlack/Discord/TelegramandTrellosandbox, independentAIbenchmark, stablecloudmodelproviderwithoutlocaltunnel, finalpublicUIhotfixdeployment/productionloaduserstudy. No'allcorecomplete'percentage claimed whilethosegatesopen.
