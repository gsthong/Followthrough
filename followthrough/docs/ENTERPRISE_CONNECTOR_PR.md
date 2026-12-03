# Official Discord and evidence-based team coordination

## Scope
Local-only expansion requested after public navigation hotfix. This branch is based on fix/workspace-navigation3c3628a; PR2 must be reviewed first or commits rebased after merge. No AWS deployment included.

## Implemented
- Official Discord REST adapter and maintained discord.py Gateway bot, no personal/self-bot tokens or handwritten Gateway.
- Protected private-workspace operator enrollment of guild/channel/user/person/project; unknown/disabled mappings ignored.
- Ordinary message→same SourceEvent/job/canonical engine; idempotent retries, full edit only, partial edit explicitly not extracted, known source deletion scrub/fence.
- Result notification at-most-once intent, mentions disabled. Plain task/proposal IDs; interactive Discord review not claimed complete.
- Project coordination endpoint surfaces actual missing owner/date, overdue, blocked, deadline drift, pending-field conflicts, workload counts and follow-up drafts marked sent:false. No LLM calls or autonomous employee messaging in this endpoint.

## Observed tests
- Latest API local suite:131passed,4Postgrestestsdeselected,1existingdeprecationwarning42.37s. No external inference.
- Allconnectors65passed5.57s, including10newDiscordfakeHTTPtests. Newcanonicalbridge3tests andcoordination5tests passed.
- Ruffclean. No liveDiscord token/install or serverevent tested; no enterprise scalability/load/SLO claim.

## Official capability evidence
https://docs.discord.com/developers/events/gateway.md and https://docs.discord.com/developers/resources/message.md . Message Content privileged intent needs actual authorization; channel/guild permissions must be reviewed by operator. No access to every employee's private chats.

## Known limitations / review gates
- No bot token supplied; live gate open.
- Partial edits require future authorized read/context recovery; currently skipped rather than guessed.
- Interactive accept/edit/reject Discord workflow not complete; Hub review remains supported.
- Feedback intent at-most-once may lose notice on crash, deliberately avoids blind resend/mentionsspam.
- Quotas/process-local safeguards need deployment edge protection; no multi-thousandemployee load test performed.
- NavigationhotfixnotyetdeployedpublicbecauseSSHIPruleblocked; nothiddenbythisPR.

## Follow-up ownership
Lead finalintegration+Postgres/runtimecheck; integrationsengineer owns adaptercontract; backendengineer owns coordinationfacts; frontend product onboarding workseparatePR. UserprovidesauthorizedDiscordtestserver/bottokenwhenready,notinchat/Git.
