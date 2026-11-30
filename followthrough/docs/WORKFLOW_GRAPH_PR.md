# Unified execution workflow and operational project graph

Based on feat/discord-enterprise (PR3), which is stacked on navigation hotfix PR2. AWS excluded by owner instruction. This is not a claim all live integration gates are complete.

## Product workflow
Authorized conversation/meeting→source/job→contextual extraction→proposal/review→canonical mutation/history/outbox→external sync/feedback→graph execution guidance→minutes/handover/ICS. Full mechanics and authority boundaries documented WORKFLOW_ARCHITECTURE.md.

## Actual implementation
- Graph is a scoped read model of existing SQL canonical tasks, people, evidence sources, proposals and dependencies, not a second database.
- Node/edge JSON + ready/blocked tasks, blocker chains, cycles, conflicting pending changes, missing provenance and explainable recommended order.
- Heuristic topological frontier sorted by date/direct-unblock count. No optimal schedule/free-time/duration/critical-path claim.
- Explicit owner/admin dependency add/remove with expected version and TaskEvent audit; cycle/self/crossscope guard.
- Native SVG graph plus accessible list, project selector, real TaskDetail, source-type filters, bounded rendering, actual pipeline counts, blocker/order panels and explicit dependency edit form.
- No raw source quotes/URLs in graph response, unavailable evidence excluded; truncated dependency scope abstains from readiness claims.

## Observed verification
- Local backend isolated suite137passed4PGdeselected1warning19.80s, no external inference.
- Graph5+dependency1 tests passed; separate traversal follow-up6passed3.04s.
- Actual API smoke created two tasks/dependency, confirmed dependent blocked, completed prerequisite, confirmed dependent ready, audit preserved. No fake graph rows/model calls.
- Frontend typecheck/build passed; simulated graph browser4checks passed before final dependency form. FinalUIverification noted in checkpoint before merge-ready.

## Open gates
FullbackendwithPostgres141passed1warning19.50sec. LatestactualDockerbrowser6/6PASS13.9sec:2realdependencyUIlifecyclecasesdesktop/mobile+4explicitlysimulatedgraph/errorcases. No modelcalls. NativegraphclickopenssameUUID,dependencyformblocksdependent,doneprerequisiteunlocksready,list/projectscope/360pxverified. These localgatespass; externalconnector/publicdeploygatesremainopen. No liveDiscord/Slack/Trello installation proved; no AWS update. No enterprise load/SLO benchmark. API dependency field conflict review remains explicit, graph doesnot silently mutate status or send messages. PR stack should be merged/rebased in order.
