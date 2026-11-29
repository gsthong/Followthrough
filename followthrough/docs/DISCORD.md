# Official Discord enterprise workflow connector

## Implemented local scope
Discord bot (not self-bot/personal account) uses maintained discord.py Gateway and a bounded fixed-host REST adapter. Enrolled guild/channel/user maps into the SAME canonical workspace/project/SourceEvent/jobs/task/history/outbox as Slack,Telegram and Hub. No Discord-only task database.

- Normal guild messages create durable extraction jobs; edits normalize revision and source object. Partial edits missing text/actor/time are ignored for extraction rather than inventing history. They require a later supported read/review path, not silently treated as full new messages.
- Deletes in an enabled known guild/channel scrub only known sources, mark evidence unavailable, fence pending extraction and reject associated pending proposals. Discord delete omits actor/time, so no sender is invented.
- Bot/webhook messages ignored; no DM ingestion, no bulk-history scraping. Message Content privileged intent explicitly required and must be enabled/authorized in Discord Developer Portal.
- Result feedback includes current task/proposal IDs. Allowed mentions are disabled to prevent @everyone or arbitrary role/user pings from model/source text. Delivery intent persists before send, uncertain outcome does not auto-spam.
- Enrollment API POST /v1/integrations/discord/connect requires private workspace admin + X-Operator-Token resource grant + consent, scoped project/person mapping, getMe/channel guild verification. Public demo cannot bind global bot credentials.

## Owner setup
1.Create Discord app+bot in official developer portal. Add bot to authorized test server with only required View Channels/Read Message History/Send Messages and appropriate permissions. No user token or unofficial account session.
2.Enable Message Content intent if allowed for app. Set DISCORD_BOT_TOKEN in ignored server env and DISCORD_MESSAGE_CONTENT_ENABLED=true only after actual authorization. Token presence alone not a live success.
3.Bind guild/channel/Discord user IDs to the verified canonical person/project through protected API. Unknown users/channels ignored, not promoted to admin.
4.Run `docker compose --profile messenger up -d discord` after building current API image. Send a real assignment and revision; verify one canonical task and feedback. Credentials currently absent, so this live gate remains OPEN.

## Verified versus pending
10 adapter fake-HTTP tests pass;3 shared bridge tests pass with isolated DB+fake messenger using actual canonical worker/test extractor. No live Discord bot installed or message consumed. Buttons adapter formatting exists but interactive accept/edit workflows in Discord are not claimed complete; review remains via Hub until interaction authorization/ACK path is implemented. Current feedback plain text IDs, not a full Discord-native workspace.

## Official references
- https://docs.discord.com/developers/events/gateway.md — Gateway/privileged intents; read before enabling capture.
- https://docs.discord.com/developers/resources/message.md — message creation/allowed_mentions/nonce/rate constraints.
These API references are integration capability evidence, not evidence of an enterprise user study. No invented accuracy, time-saved or active-user counts.
