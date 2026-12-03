# Calendar pilot checkpoint — 2026-12-01

Docs-only handoff requested by owner; application implementation already in PR #9, commit568f703. This PR stacks on feat/calendar-workflow. No new application code or test run in this checkpoint.

## Verified
- Slack test channel receives actual user messages through Socket Mode; LIVE_AI assignment/correction retained one canonical task.
- Trello test board read/write verified; existing task synced to one real card, no duplicate across five queued historical versions.
- Automatic Calendar outbox/OAuth/refresh/deterministic event IDs/per-destination dashboard implemented. Prior implementation tests:162backendincluding4Postgres,76connectors,4simulatedCalendarUI checks; build/typecheck passed.
- Owner supplied Google OAuth Web client and dedicated calendar ID; saved only in ignored0600.env, not Git. API/automation recreated successfully. Owner confirms local web reachable.

## Not complete
Google user consent has NOT been completed or verified. No live access/refresh token or Calendar event creation/update is claimed. Calendar remains setup_required until actual consent, calendar verification and worker result. TrelloDone reverse path still needs live acceptance. AWS latest deployment remains unverified; runtime local, not independent24/7cloud.

## Resume steps
1.Open private Slack pilot workspace in local Control Center using privately stored session. Never put session/operator/provider secrets in chat or PR.
2.Integrations → Connect Google Calendar → choose account authorized as Google OAuth test user → inspect permissions and Allow.
3.Verify callback/current-user-state checks and refresh-token private file, then actual event read. Compare same canonical UUID/date/title across Slack/Trello/Calendar/dashboard.
4.Change task deadline via enrolledSlackchannel; verify samecard/event updated and partialerrorsvisible. Testcompletion separately.
5.Record actual evidence and rotate chat-exposed platform/client secrets before formal handover.

## Security
No credential values, private sessions, OAuth JSON or calendar secret URLs included. Runtime.env/.cache ignored; do not attach them to PR. Existing private Google OAuth volume must be backed up securely by operator. OAuth user approval cannot be replaced by owning client credentials.
