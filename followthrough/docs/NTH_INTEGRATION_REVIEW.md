# nth → followthrough integration review

Status: draft; review against real code, not screenshot/test-count claims. Contributor branch origin/nth b096d55, baseline b71cb86; current work preserved ec78c6b before merge. No unrelated work reset. Merge currently being repaired/tested locally, not declared green.

## Valuable contributions retained
- Honorific/accent/alias person resolver; ambiguity does not invent identity.
- Persona demo switch, colleague session, visible-tab polling.
- Drift and blocker telemetry, source count, version history inspector.
- ICS export and shareable minutes/digest.
- Stored conversation source stream, meeting archive, people/projects, clarification review, grounded decisions.
- Improved candidate ranking and date parsing.
- Socket Mode intent and optional embedded worker deployment.

## Required corrections / ownership
| ID | Finding reproduced or directly read | Impact | Owner / minimal change | Acceptance |
|---|---|---|---|---|
| N1 | Socket binding deleted another tenant's connection, selected latest session, auto-mapped unknown Slack user to admin | Wrong tenant and fabricated authority | Lead: preserve operator grant/private workspace, remove latest-session auto-binding and auto-admin | Demo/member cannot bind global resources; unknown user/channel ignored; pause remains paused |
| N2 | Socket handler ACKed even enqueue failure; hand-written WebSocket omitted protocol checks | Lost messages / unreliable Slack | integrations-engineer: maintained slack-sdk transport, durable success before ACK, bounded dispatch | 5 boundary tests; no ACK on failure/timeout; actual SDK import verified; live event separate gate |
| N3 | Private switch-person and colleague-token allowed member elevation; people creation unrestricted | Workspace impersonation | Lead: persona switch demo-only, private token issuance/people admin-only | Negative private-member tests plus demo collaboration still works |
| N4 | Decision fuzzy overlap accepted negation-reversed model statement | False meeting decision | Lead: exact current-source decision spans, no paraphrase overlap as semantic proof | Reproduced negation regression rejected, positive exact decision persists |
| N5 | 'Thứ năm tuần sau' from Monday resolved current Thursday | Wrong deadline | Lead: calendar-next-week arithmetic | Three calendar-week regressions pass |
| N6 | Stored source stream not actually included in model context | Separate tasks despite same evolving commitment | Lead: bounded workspace/project/thread prior sources + task histories sent to extractor; explicit correction prompt | Same canonical ID when 'A làm BCD' corrected to 'A làm TEF'; future/removed/cross-tenant context excluded |
| N7 | Clipboard success reported without awaiting API; source/poll errors hidden | False success / stale UI | frontend-engineer: await clipboard, explicit error/degraded state | Rejected clipboard does not show copied; 401/500 not silently empty |
| N8 | Web Speech may send audio with only recording consent; stale callbacks | Unconsented processing / stale transcript | frontend-engineer: both consents, cleanup and generation checks | No start without both consents; reset/unmount ignores old result |
| N9 | Browser slices Python-codepoint offsets as UTF16 | Wrong evidence highlight after emoji | frontend-engineer: codepoint slicing + exact quote check | Emoji-before-quote highlighting exact |

## Current observed commands
- Initial new branch regression: 5 failed / 2 passed (three date errors, two negated decision cases); not xfailed.
- Merged backend first broad run:104 passed /1 failed /4 deselected; remaining failure is authored fixture paraphrase no longer accepted after N4 fix; fixture must contain an exact supported decision, not weaken validator.
- Frontend targeted fixes: typecheck/build PASS; actual merged Docker browser checks pending restart.
- New Socket boundary tests:5 passed; maintained slack-sdk3.48.0 installed. Live Slack not claimed.

## Open evidence needed before merge-ready
- Full combined backend/connectors/PostgreSQL suite and Ruff.
- Updated web production build + actual collaboration/source/export/version E2E.
- Slack auth.test + apps.connections.open/actual event when owner supplies configured tokens. Current checked presence: app/bot/signing tokens absent in lead's config.
- Meeting minutes/export and contextual correction acceptance on actual model, distinguishing fixture from live.
- AWS deployment not performed: need IP, SSH user/key path, domain/DNS and explicit target authorization.

Do not equate a draft PR with agent execution or a green production release. Each result must link to a command/output/checkpoint. Preserve both source histories.
