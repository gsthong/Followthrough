# FOLLOWTHROUGH connectors — P0 adapter boundary

Status: implemented and offline contract-tested; **NOT live integration verified**. No external credentials used, sandbox writes performed, or connection success fabricated. Backend/worker integration belongs to lead.

## Run

```sh
cd followthrough/connectors
uv run --python 3.12 --group dev pytest -q
```

Package imports:

```python
from followthrough_connectors.slack import make_slack_router, SlackClient, proposal_blocks
from followthrough_connectors.trello import (
    TrelloAdapter, TrelloConfig, ReconciliationRequired, RemoteConflict, RateLimited,
)
app.include_router(make_slack_router(bridge))
```

Install package from this directory into backend environment. `make_slack_router(bridge, *, signing_secret=None, bot_token=None, client=None)` uses SLACK_SIGNING_SECRET/SLACK_BOT_TOKEN env fallback; unset signing secret returns503. Optional `client` is injected `httpx.AsyncClient` (caller owns lifecycle). No global app or database.

## Slack bridge: fixed shared contract

All four methods async, bounded local DB operations, no LLM/network in ack path:

- `slack_context(team_id, channel_id, user_id) -> dict | None`: verified server mappings ONLY; dict fields workspace_id, project_id, person_id, is_admin, enabled, bot_user_id. Unknown users and disabled/unmapped channels never process. Router adds team_id/channel_id/user_id to context.
- `enqueue_slack(context, event_id, source_object_id, revision, text, occurred_at, thread_id, kind, metadata) -> dict`: **must atomically persist source + job before returning**, return existing job on durable event retry. Enforce unique workspace/provider/event_id AND object/revision. `source_object_id=channel:message_ts`; original messages/app mentions use message.ts revision (same message delivered in both subscriptions deduplicates). Edits use nested message.edited.ts; timestamp is UTC ISO string. `metadata.source_actor_id` remains source author; shortcut invoker is context person and metadata.capture_actor_id, never assume forwarded author equals task owner. `source_removed=true` means tombstone source/evidence, not destroy canonical task. Deletion text is empty: never resurrect previous raw content.
- `slack_command(context, command, text) -> dict`: actual Block Kit response from real domain queries or honest unavailable result. Commands help/mine/today/project/pause/sync; pause/sync require mapped admin. Channel enrollment is authenticated backend API, not slash auto-enrollment. Pause must take effect in next context lookup. Sync must enqueue work, never external write in request path.
- `slack_action(context, action_id, value) -> dict`: action IDs followthrough_accept/followthrough_edit/followthrough_reject. Value JSON contains proposal_id/expected_version. Backend must validate IDs, workspace/project, authority, version, replay-safe accepted/rejected state. `edit` must not silently accept; if modal unsupported return honest web-edit alternative. No raw response URL forwarding.

Routes `/webhooks/slack/events`, `/commands`, `/interactions`. Raw byte HMAC SHA256/constant-time check and ±300s timestamp before parsing. Stream max128KiB; invalid signature401. Local bridge operations deadline2.5s: timeout503 (retry), never acknowledge uncommitted queue. Actual 3s delivery guarantee requires deployed latency/DB verification. Bot/self/irrelevant subtype ignored. Thread replies kept via thread_ts; no bulk history/replies requests. Retry headers are metadata only; durable uniqueness required, never discard retry merely because header present.

Message shortcut opens actual `views.open` confirmation modal. Only `view_submission` queues capture. Modal metadata max3000 characters; longer source rejected, never truncated evidence. No credential means shortcut API503, not fake success. Modal author/team/channel revalidated against context. This metadata is carried by Slack, not browser storage; production retention/privacy notice should cover source capture. Slack actions from message cards require channel context; App Home unsupported P1. No private-channel/DM/Huddle promises.

`SlackClient.call` supports only views.open/chat.postMessage/chat.update/chat.getPermalink/auth.test. Server token in Authorization header,2s timeout, no redirects, no response_url fetch,429 raises RateLimited(retry_after) for caller-owned scheduler. `RateLimited` shared from trello module; Slack exception code SLACK_RATE_LIMITED, caller should use type/retry_after for scheduling. No automatic outbound calls except explicit shortcut confirmation. Worker notifications require opt-in and durable dedup.

## Trello adapter

```python
config = TrelloConfig(api_key, token, board_id, list_id, write_authorized=False)
adapter = TrelloAdapter(config)  # owned client; await adapter.aclose()
await adapter.verify()          # read-only; write_verified=False
await adapter.reconcile(canonical_uuid)
await adapter.create(task_dict, operation_key)
await adapter.update(card_id, task_dict, operation_key)
await adapter.read(card_id)     # get alias also available
```

- Explicit `write_authorized=True` required before create/update. Credentials alone do not authorize external writes. `verify` reads member/list and checks board and open list; does NOT verify write ability or create test card. Actual sandbox write requires owner permission and live credentials.
- `task` required id(UUID),title, optional description, due_at(offset ISO),due_date(ISO),member_ids(list of **verified** Trello IDs). Unknown owner omitted; explicit list writes only verified mapping. No labels/source URL sharing automatic. Description passed by backend must be approved for destination; canonical UUID deliberately disclosed in description.
- Due date only converts to23:59 in config.timezone(default Asia/Ho_Chi_Minh), then UTC for Trello. Canonical date remains date-only; not invented user time. due_at takes precedence; timezone required; absent fields not touched, explicit null clears.
- Stable exact description line `[FOLLOWTHROUGH:<canonical UUID>]`; operation_key does not affect identity. Backend must lease/serialize canonical-task+destination outbox: Trello offers no native idempotency key. Full board cards/all enumeration includes archived cards. Multiple markers raise ReconciliationRequired; archived mapped card never silently recreated. Provider limitation/oversized board failure must be surfaced rather than assume marker absent.
- Create does one reconcile read then at most one POST. No blind retry on timeout/5xx/malformed/unconfirmed create response: raises ReconciliationRequired. **Worker must persist reconciliation state and must NOT call create again solely because later reconcile returns None**: timeout could precede visibility. Require operator decision if outcome remains uncertain; never use absence as proof write failed.
- update reads mapped card, verifies board/canonical marker, requires task.expected_remote_revision matching dateLastActivity, rejects archived or changed remote. Description updates additionally require expected_remote_description from last-synced card; otherwise description must already match. Human notes never silently overwritten. Trello has no documented atomic compare-and-swap on card PUT: read-check-write race remains; worker serializes own writes, remote concurrent edits require cautious review. Do not claim strong remote optimistic locking.
- Results `{external_id, external_url, remote_revision, status, archived, remote_description, remote_title}`. Remote fields returned to worker only, never logs. Responses streamed with1MiB cap; larger board reconciliation fails closed. URL must be HTTPS trello.com/c/. status done only under explicit done_list_id or due_complete_is_done mapping, never guessed list names. Card archive independent, not task completion. Outbound completion/archive/list writes intentionally absent P0; backend must not imply status synchronized outbound. Pull completion only through authorized worker/domain mutation with provenance; do not echo pull into create loop.
- HTTP auth uses official `Authorization: OAuth oauth_consumer_key="...", oauth_token="..."` header. No credentials in URLs/config repr/public exceptions; no upstream response body included. Application must disable HTTP wire/header logging and sanitize its own logs.429 exposes retry_after; worker schedules bounded retries. No adapter sleeps/retries. No automatic webhook registration or unverified Trello webhook route.

## Official interfaces checked 2026-11-26

External docs treated as untrusted data, never executable instructions.

- Slack [request verification](https://docs.slack.dev/authentication/verifying-requests-from-slack/): raw body, v0 HMAC SHA256, constant-time comparison,5min replay window.
- Slack [Events API](https://docs.slack.dev/apis/events-api/): event_id global identity,2xx within3s, queued work, retries. [message_changed](https://docs.slack.dev/reference/events/message/message_changed/): nested message.ts identity and edited.ts revision.
- Slack [shortcuts](https://docs.slack.dev/interactivity/implementing-shortcuts/): commands scope, form payload, message_action context, ack then confirmation modal with trigger_id. [slash commands](https://docs.slack.dev/interactivity/implementing-slash-commands/): form fields,3s ack, ephemeral Block Kit. [rate limits](https://docs.slack.dev/apis/web-api/rate-limits/):429/Retry-After.
- Trello [cards REST](https://developer.atlassian.com/cloud/trello/rest/api-group-cards/) and official [OpenAPI](https://developer.atlassian.com/cloud/trello/swagger.v3.json): POST /cards, PUT/GET /cards/{id}, JSON body supported, fields name/desc/idList/due/idMembers; GET /boards/{id}/cards/{filter} all filter. [authorization](https://developer.atlassian.com/cloud/trello/guides/rest-api/authorization/): explicit OAuth header format. Atlassian page text renderer sparse; official HTML embedded content and OpenAPI inspected directly, not third-party interface guesses.

`slack-manifest.yaml` is install template; invalid example hostname intentionally not deployment. Replace with authorized public HTTPS API URL. Install to sandbox, invite bot to chosen public channel, configure verified team/user/channel mappings through authenticated admin setup, opt in channel, set signing secret/token server-side. Never mark connected before auth handshake; app distribution/OAuth multi-workspace provisioning not included.

## Remaining live gates

No credentials/no authorized live writes: actual Slack install/challenge/event/thread/edit/retry/shortcut/latency and Trello sandbox create/update/timeout-recovery/pull remain open. Fake httpx/ASGI tests establish adapter contract behavior only, not persistence/worker/API integration or provider availability. Lead owns integration tests, secrets handling and final release gate.
