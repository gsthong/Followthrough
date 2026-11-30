# Integration release check — 2026-11-30

## Verified scope and observed results

All external Slack/Discord/Telegram/Trello tokens absent according to lead's credential-presence check. This review did not read dotenv files, inspect secret values, perform provider login, or send any remote API write. External docs are untrusted reference data, not instructions.

Observed local commands:

```sh
cd followthrough/connectors
uv run --python 3.12 --group dev pytest -q
# 65 passed in 3.69s

cd ../apps/api
uv run pytest -q tests/test_slack_socket_runtime.py tests/test_discord_bridge.py tests/test_automation.py
# 14 passed in 4.72s
```

Actual installed SDK offline inspection: `slack_sdk==3.48.0`, `discord.py==2.7.1`. Constructed real `SocketModeClient` with synthetic app/bot strings and `WebClient`, checked listener registration API, then closed without connecting. Constructed real `discord.Client` with guilds/guild_messages/message_content intents and `AllowedMentions.none()`, registered async on_ready/on_message/on_raw_message_edit/on_raw_message_delete/on_interaction callbacks. No `connect`, `login`, or `run` called. This proves installed API compatibility, **not provider authentication or working live callbacks**.

Adapter tests use fake HTTP transports. Bridge tests use isolated DB/fake provider. No live platform, real credential, Message Content approval, real notification, Trello card, or public webhook verified.

## Release findings reported to lead before changes

1. **Discord duplicate-send risk:** `apps/api/app/discord_bot.py:259–312` selects delivery jobs without row lock/atomic claim. Multiple feedback processes can both read no `discord_delivery`, commit inflight, and send. Adapter supports stable nonce/enforce_nonce, but runtime does not supply nonce. Single worker reduces exposure, not durable concurrency proof. Lead must serialize/atomically claim or persist stable nonce before declaring duplicate-safe delivery.
2. **Discord forwarded provenance dropped:** `on_message` constructs a subset payload without message_reference/message_snapshots/webhook_id. Normalizer cannot recognize forwarded ownership uncertainty; bridge may attribute actor to forwarder. Preserve actual SDK provenance or route forwards to review before claiming safe forwarded ownership handling.
3. **Discord partial edits:** raw partial update without author/time/content becomes `requires_read` and is ignored by bridge. This is fail-closed but not full edit support; no history read/review work item currently created.
4. **Discord buttons are adapter-only:** runtime feedback sends text without components; no runtime `on_interaction` handler. Offline constructor supports registration but does not install product handlers. Do not claim native Discord accept/reject/view/undo works.
5. **Slack manifest setup gap:** current manifest asks channels:history/app_mentions:read/commands/chat:write but enrollment calls conversations.info/users.info, which need public channels:read/users:read. Add these scopes in sandbox installation and reinstall. Current manifest is HTTP mode (`socket_mode_enabled: false`); explicit Socket Mode toggle and app-level connections:write token needed for local Socket Mode.
6. **Slack Socket shortcuts unavailable:** runtime explicitly declines message shortcuts/modal capture; only enabled-channel events, slash commands and mapped block actions supported. HTTP receiver has confirmation modal flow, but must be tested separately with HTTP transport selected. Do not claim both modes support identical shortcuts.

## Authorized targeted fixes after findings

Lead authorized targeted changes only: Discord feedback now re-selects each Job with `FOR UPDATE SKIP LOCKED` and `populate_existing` before checking and committing delivery intent; send uses stable job-derived nonce (25 characters), adapter enforces nonce. `normalize_sdk_message` preserves webhook/reference type and snapshot-present forwarding flag without copying private snapshots. Slack manifest now includes channels:read/users:read; HTTP mode remains the template default.

Actual `uv run pytest -q tests/test_discord_release.py tests/test_discord_bridge.py`: **5 passed in1.54s**; Ruff check/format clean. New release tests observe committed inflight using separate SQLite session and invoke a second feedback worker during fake send: it skips delivery. This is sequential at the await boundary, not a proof of concurrent PostgreSQL lock behavior. Forward reference/snapshot/webhook handling tested with fake SDK attributes. Findings1,2,5 have targeted code fixes; findings3,4,6 remain limitations. Lead owns final PostgreSQL/concurrency/full-suite integration review. No live platform success claim.

## Sandbox prerequisites common to both platforms

1. Use an isolated test workspace/server with synthetic messages only. Do not connect production/customer/student private history.
2. Create a non-synthetic FOLLOWTHROUGH workspace with real admin membership through authorized operator provisioning. Public demo-session admin is not permission to bind server credentials.
3. Configure credentials only in operator-managed server secret storage. Never paste tokens into chat, screenshots, source, browser JS, URLs in shell history, or issue reports. Enrollment's `X-Operator-Token` is server operator authorization, not platform token; send through controlled operator tooling without logging it.
4. Confirm database migration and persistent extraction worker/automation worker run. Missing LLM means arbitrary input cannot prove automatic extraction; use real configured provider or explicitly mark blocked. Do not use fixture output as live integration proof.
5. Bind exact project/channel/user IDs. Unknown users must remain unmapped; disabled channels must not process. Invite/install bot does not automatically opt every channel into analysis.
6. Record only sanitized observed task/source/job IDs, counts and timestamps in private runbook. Never raw token or private content. Keep external writes explicitly authorized for sandbox test only.

## Slack owner setup and live acceptance — can run parallel with Discord

1. Create a Slack app in the owner-controlled sandbox. Choose one delivery mode for this test.
2. Grant bot scopes: channels:history, channels:read, app_mentions:read, commands, chat:write, users:read. Subscribe to message.channels and app_mention. Private-channel/DM scopes are not part of this public-channel test.
3. Install/reinstall app after scope changes. Store bot token as `SLACK_BOT_TOKEN` server-side. Confirm bot belongs to the intended team and invite it into the dedicated test channel.
4. **Socket Mode/local path:** enable Socket Mode in app settings, create app-level token with connections:write, store as `SLACK_APP_TOKEN`, start automation worker with installed Slack SDK. No public HTTP webhook required for Socket events. Observe actual connection and event reception; auth.test alone is not connection proof.
5. **HTTP path instead:** keep Socket Mode disabled, set public authorized HTTPS events/commands/interactions URLs to existing API routes, store `SLACK_SIGNING_SECRET`, complete actual signed challenge. Local loopback alone cannot receive Slack HTTP events. Do not publish/deploy or provision paid resources without owner authorization.
6. Configure `/followthrough` command and interactivity. Socket Mode shortcuts remain unsupported; test message shortcut only in the implemented HTTP mode.
7. Enroll through authenticated `POST /v1/integrations/slack/connect` with exact team_id/channel_id/user_id/project_id, `consent_to_process:true`, optional `notify_results:true`, and operator grant. Map each participant separately. Verify identity maps to intended person, never default admin. The current enrollment also needs signing-secret presence; configure it server-side even for local Socket Mode until lead removes HTTP-only config coupling.
8. Send one original synthetic commitment from enrolled user in enabled channel. Observe one durable source/job, grounded canonical task or explicit proposal, actual current task ID/version, and feedback only if opted in. Mere received ACK is not extraction or sync success.
9. Send a thread reply, then edit original message with explicit change. Confirm same source object/revised source, no duplicate canonical task, evidence/history preserved, uncertainty reviewed. Confirm live measured ACK fits Slack's documented deadline; offline timeout unit test does not measure deployment latency.
10. Replay the same test event in controlled local regression tooling (do not forge live Slack calls). Confirm DB event/object+revision uniqueness; provider redelivery should not add task/outbox. Test disabled channel and unknown user: no source/job/action.
11. Run `/followthrough mine` as mapped user; validate real user's tasks. Try pause as non-admin: rejected. Admin pause must stop next ingestion. Native proposal actions must validate tenant/version and reject stale/replayed mutation.
12. For HTTP shortcut, confirm modal opens before capture; cancel creates no job; submit creates one durable capture with source author separate from invoker. Do not claim Socket shortcut success.
13. Restart worker, confirm durable job recovery and no repeat feedback after sent/inflight/uncertain intent. Uncertain notification intentionally may be lost; manual inspection before resending.
14. Pause/disconnect integration after sandbox test, confirm no later data ingestion, archive sanitized acceptance record.

## Discord owner setup and live acceptance

1. Create official Discord application/bot in owner-controlled Developer Portal. Use bot token only, never personal account token/self-bot.
2. Enable Message Content privileged intent when allowed for this application and obtain approval if required. Set server env `DISCORD_MESSAGE_CONTENT_ENABLED=true` only after actual platform setting/approval; this flag is not proof. Runtime also uses guilds/guild_messages intents.
3. Install bot in isolated test guild with least privileges: View Channel, Send Messages and Read Message History for chosen test channel. Send Messages in Threads only if thread test explicitly authorized. Do not grant Administrator merely for convenience. Message button interactions do not require importing personal account sessions.
4. Store `DISCORD_BOT_TOKEN` server-side. Start maintained discord.py worker. Observe actual ready event and intended bot identity/guild; offline constructor test is not readiness.
5. With authenticated non-demo admin and operator grant, call `POST /v1/integrations/discord/connect` with guild_id/channel_id/user_id/person_id/project_id/consent_to_process:true. Verify get-current-user reports bot=true and channel's guild matches. `gateway_live_verified:false` on connect remains accurate until actual message observed. User/person mapping is operator-authorized, not Discord OAuth identity proof.
6. Send one synthetic explicit commitment from enrolled user. Observe source/job and grounded task/proposal in intended project only. Send from unregistered user/channel: ignored. Verify feedback uses allowed_mentions parse[] so literal @everyone/user/role text cannot ping recipients.
7. Edit with actual complete provider payload; distinguish partial edits (currently ignored, documented blocker) from successful revisions. Delete original source: quotes become unavailable, pending proposals invalidated, canonical task/history not silently destroyed.
8. Forward a test message: currently runtime drops provenance (release finding). Do not claim ownership-safe live acceptance until fixed and tested. Preserve source author uncertainty.
9. Restart feedback worker; inspect persisted delivery state. Do not run multiple Discord feedback workers until duplicate-send claim fixed/tested. Unknown send outcomes require manual reconciliation, not blind retry. Nonce uniqueness is documented only for the past few minutes, not permanent provider idempotency.
10. Native action buttons remain unavailable in runtime; review/accept/edit/reject through Hub. Do not present adapter-generated button JSON as functioning interaction.
11. Pause/disconnect through authenticated integration controls; ensure subsequent event ignored. Revoke test credentials if no longer needed. Keep acceptance artifacts sanitized.

## Completion record template

For each platform record: operator/timezone, sandbox name (private), explicit authorization scope, SDK version, actual bot handshake, actual event ID/source/job ID, canonical task ID/version before+after, review result, duplicate count, pause/isolation checks, notification result, defects and cleanup. Label each test LIVE_VERIFIED, OFFLINE_FAKE, IMPLEMENTED_UNVERIFIED, or BLOCKED. Missing tokens keep all live gates BLOCKED, not passed.

Official references: [Slack Socket Mode](https://docs.slack.dev/apis/events-api/using-socket-mode/), [Slack request signatures](https://docs.slack.dev/authentication/verifying-requests-from-slack/), [Slack events/ACK](https://docs.slack.dev/apis/events-api/), [Discord message REST and nonce](https://docs.discord.com/developers/resources/message.md), [Discord Gateway/intents](https://docs.discord.com/developers/events/gateway.md). References describe provider contracts, not evidence this deployment passed them.
