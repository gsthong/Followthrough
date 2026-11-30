# Unified enterprise workflow architecture (implemented core and explicit limits)

## One canonical execution lifecycle

```text
Authorized Slack / Discord / Telegram / transcript / Hub capture
  → SourceEvent (workspace/project, verifiedactor, eventtime, providerrevision, text)
  → Durable Job (idempotent source, lease/fencing, boundedretry)
  → Context assembly (currentproject/thread sources + task history)
  → Structured commitment extraction (current quote, owner/date/target candidates)
  → Semantic/domain validation + policy
      → pending Proposal when ambiguous/conflicting/high-impact
      → confirmed canonical Task mutation when explicit and authorized
  → TaskEvent + TaskEvidence + Outbox in same transaction
  → destination sink (Trello implemented), result feedback, periodic opted-in pull
  → canonical task version updates, graph blockers/order recalculated
  → source minutes / project handover / ICS export
```

This is not one pipeline per platform. Every surface refers to canonicalUUID and same source/proposal/task/history models. External cardID is mapping only. Sources/quotes prove provenance, not semantictruth alone.

## Three product workflows
1. Meeting capture→speaker/assigneeevidence→reviewlead→approvedtasklist/minutes. Uploadernotautomaticallyrequester; same-linelabelaliasresolutionconservative; decisionnegationnotparaphrasedaway.
2. Later chat changes requirement/owner/date→contextretrieval→PATCHsametask→before/afterhistory→pendingconflictifmanualfieldlocked. Live BCD→TEF sameUUID acceptance existed, not broadbenchmark.
3. Team execution→dependencies/blockers→explainablenext-workorder→status/feedback→cleanhandover. Draftfollowupsnotautosent; remoteunknownwritebecomesreconciliation.

## Graph read model, not another database
GET/v1/projects/{id}/graph materializes existingSQLrelations. Node task/person/source/proposal; edge depends_on/assigned_to/supported_by/proposes_change. No copiedtaskstore, no graphDB/server, no embeddingsnecessaryforthisreadmodel. JSONscopebyworkspace/project, sourcesprovider+UUIDonly (no privatequote/URL), bounded100tasks/200dependencyrows/100sources/100proposals. UIrendersatmost40nodesandprovidesaccessiblelist.

### What graph supports
- Ready tasks: active work with all prerequisite tasks done and no unresolved/cyclic dependency. Cancelled prerequisite doesnotprove completion.
- Blocker chains: bounded traversal explains why a task waits and what upstream work blocks it.
- Cycles: surfaced notsilentlyordered; mutationAPIrejectsself/cycle/crossscope.
- Conflicts: pendingproposalssamefielddifferentvalues groupedforhumanreview.
- Orphans: noavailableevidencesource detected, not proof taskinvalid (manualtasksallowed).
- Recommended order: Kahn topological frontier, earliestdate first, then higherdirectunblockcount, deterministicIDtie. **Heuristic, not global optimum, worker-capacity plan or critical path.** No durations/free-timeinvented.
- Dependency editing: explicit owner/admin operation with expectedversion; taskhistory records add/remove and graphrefresh. Noautotransfer/notification/datechangefrommerelyviewinggraph.

## Supported operational boundaries
Workspaceauth, explicitconnectorenrollment, consent, sourceidempotency, expectedtaskversion/manualfieldlocks, scopedmemoryandgrounding, persistedjob/outbox. Ifdatasettruncated, graphdoesnotclaimunknownworkready. Process-localquotasnotdistributedenterpriseSLO. No loadbenchmarkforthousandsemployees.

## Platform capability contract
Slack/Discord/Telegramofficialbot/appconnectors requireactualtokens/install/permissions. Discordmessagecontentintentmustbeauthorized,partialeditsnotguessed. Trelloexternalwritesrequireexplicitdestinationauthority. Jira/Notion/CalendarOAuthnotimplementedmerelybecausehandover/ICSexists. Neithergraphnorworkflowoverviewmaylabelunconfiguredproviderconnected.

## UI journey acceptance
Freshusernavigationmustopenanisolatedworkspaceorstatewhyoneisrequired. Workflowpagecountsactualcapturedsources/pendingproposals/tasks/syncstates andexports; noillustratedprogresspercentage. Clicktasknodeopenssamecanonicaldetail/evidence/history; projectselectorchangesgraphscope. Addprerequisite→blockedchain→doneprerequisite→ready recalculated in same DB. Browserchecks/liveintegrationsreportedseparately.
