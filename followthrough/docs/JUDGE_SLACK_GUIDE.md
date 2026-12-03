# Judge Slack guide — isolated showcase, no API key required for judges

Review date: 2026-12-03. This guide describes actual supported paths, not proof of a live installation. Organizer supplies the real Slack invitation, channel and Hub URL privately; no URL/token invented here. Judges never need an LLM API key, app token, signing secret, operator token or backend admin credential.

## Verified showcase baseline — 2026-12-03

The public deployment now has a verified showcase baseline; see `DEMO.md` for the
five-minute runbook. In short:

- Public Hub: `https://followthrough.3-107-40-202.sslip.io`; `/api/ready` returned
  HTTP 200 with `database=true`, `llm_configured=true`.
- Showcase workspace `48a504f0-8633-43d8-a481-ec32b487eb41`, project
  `2f9696d1-4dea-431c-8259-10fd2e8fbed7`, join code `2AX3-E8ER` (member role,
  expires 2027-01-01).
- Slack `connected` to channel `C0CMSBBR23H`; Trello `connected` with write
  authorization to board `6b0e2993614f9e7cde9659f2`; ASR `configured`.
- A real meeting-transcript job (`5b3039b8-569a-4af7-8285-bd89a3fdcb8e`) finished
  with `model_status=LIVE_AI` and produced a grounded `CREATE` proposal; accepting it
  created canonical task `86e65301-b53c-4458-bad1-475e1657924d` and synced the same
  task to Trello card `FU7AHCf6`.
- The existing task `99253de3-2893-4e8d-856d-3368d58e82d6` keeps real Slack evidence
  plus a labelled manual correction and remains synced to its original Trello card.

Known limits: the Trello board is still `org` visibility, so use screen share unless
the owner makes it public; the joined account is a member, not admin; and the Slack
phrase with a time of day (`thứ 5 13h00`) produced an empty-patch `PATCH` proposal with
a due-date clarification instead of an automatic due-date change. The deterministic
due-date model is date-only. Do not claim that Slack time-of-day path works.

## Operator setup before inviting judges

1. Use a dedicated Slack sandbox and a FOLLOWTHROUGH workspace with `kind=showcase`, `synthetic=false`. Use fictional meeting/task content only. A shared showcase is visible to its participants: never put private customer or employee data there. Keep unrelated production channels disconnected.
2. Install official Slack app and invite its bot to one designated public showcase channel. Required scopes include channels:history, channels:read, app_mentions:read, commands, chat:write, users:read. Reinstall after scope changes.
3. For local Socket Mode, enable Socket Mode and configure server-only bot/app tokens (app token connections:write). Start maintained Slack SDK worker. No public webhook required for this mode. Configure `/followthrough` and interactivity in app settings. HTTP mode requires authorized public HTTPS endpoints and raw-signature verification instead; do not claim HTTP shortcut works through Socket Mode.
4. Provision the showcase using controlled operator tooling. Authenticated workspace admin plus operator resource grant calls `/v1/integrations/slack/connect` with exact team/channel/project IDs, `consent_to_process:true`, `auto_enroll:true`, and `notify_results:true` only if results may be posted in that shared channel. These setup requests are **operator-only**. Do not send operator grant to judges or browser JS. Auto-enroll is rejected outside showcase workspaces.
5. Enroll operator's own Slack identity explicitly. New judges posting in the enabled channel are verified through Slack users.info as same-team human, active/non-app user. Each receives a **new member** person record, never admin and never merged with another person merely because display names match. Existing names receive suffixes. Workspace cap60 people; invite a small panel and clean up afterward.
6. Joining Slack workspace alone does not enroll all channels or ingest history. Only posting/command/action in the explicitly enabled channel can trigger membership lookup. A disabled or different channel remains out of scope. First lookup can require a provider call: users.info may exceed receiver2.5s budget; if needed wait for provider retry/retry the command. Do not label first-click timeout as extraction success.
7. Optional Hub access uses a member invitation from the showcase's own authenticated invitation workflow; Slack identity does not automatically create a browser session. Give judges member role, not admin/operator. Avoid distributing reusable admin credentials. No cross-workspace task access should be granted.
8. Confirm real model readiness and one synthetic custom-input extraction before judges arrive. `LIVE_CONFIGURED` means configuration, not measured provider health. If model unavailable, disclose manual-only capability rather than use fixture output as live AI.
9. Keep Trello sandbox write authorization separate from Slack enrollment. Only explicitly authorized board/list gets outbox writes. Verify mapped task/card ID and actual API result before saying synced. Google Calendar also requires authorized OAuth configuration; capability label alone does not prove a live event.

## Judge flow: roughly five minutes

1. Accept organizer's real Slack invitation and open the designated showcase channel. Read the capture/retention notice. Do not post personal data. Bot sees only permitted Slack events, not arbitrary private conversations, DM inbox or Huddle audio.
2. Post an original fictional self-commitment, for example: `Tôi nhận hoàn thiện tài liệu API thử nghiệm trước ngày 05/12/2026.` Keep original message as evidence. Auto-enrollment creates an ordinary member after provider verification; no judge API key needed.
3. Wait for actual result. Inspect task/proposal ID, grounded evidence and state. Acknowledgment only confirms durable reception, not completion. An ambiguous sentence should remain pending/review, not silently assign a person/date.
4. Run `/followthrough mine` to inspect tasks linked to your verified person; `/followthrough today` or `project` reads real scoped data. Asking in a different channel must not silently enable that channel. Member `/followthrough pause` or `sync` must not gain admin rights.
5. For a proposal, use native **accept/reject** only where an authorized review card is supplied. Review authority is checked by shared domain engine, not mere channel membership. Unauthorized review must fail safely; stale/repeated review reports already reviewed/version changed and must not mutate again. Review in Hub if current card lacks a supported action.
6. Reply in the thread with a clear change referring to the original deliverable. Then edit the original message with explicit correction. Inspect canonical ID/history/evidence in Hub: event handling preserves channel:message identity and edited revision/thread ID. Semantic matching is not guaranteed; uncertainty should produce review rather than force a merge.
7. **Native Slack edit button is not implemented.** The current bridge returns a Hub-edit alternative. Edit task through Hub using expected version; editing source Slack text is a separate supported source-revision path. Native Socket Mode message shortcut/modal capture remains unsupported; use enabled-channel capture or verified HTTP shortcut mode if separately tested.
8. For decisions/meeting minutes, import or paste only your authorized fictional transcript into Hub; inspect source IDs and exact evidence. Audio transcription is optional, requires explicit consent and configured ASR. An ASR status label is not a recorded successful transcript or speaker-identification proof.
9. If Trello/Calendar are connected in this sandbox, inspect actual destination link and sync result. No task destination should be described as updated merely because an outbox was queued. Never ask judge to paste credentials into Slack.

## Safety and cleanup for operator

1. Pause the integration/channel after judging. Confirm one later synthetic message creates no source/job/action. Disconnect when finished and revoke test tokens if no longer needed.
2. Member mapping remains scoped to showcase. Do not remap judge to admin, reuse another user's identity or silently attach the Slack team to another tenant. Team binding conflict must return409.
3. Delete/reset showcase data only through authorized product retention controls; do not erase audit history or production data to make a demonstration appear clean. Source deletion removes quote availability and re-evaluates pending work, not silently destroys canonical tasks.
4. Retain sanitized IDs/timestamps/counts for acceptance evidence, never actual Slack messages/tokens. Record true status: LIVE_VERIFIED only after real event+mutation+result observed; OFFLINE_FAKE for adapter tests; BLOCKED when credentials/network authorization missing.

## Review evidence and limits

Observed commands, with LLM env values blank only for the test process (no secret values inspected):

```sh
cd followthrough/connectors
uv run --python 3.12 --group dev pytest -q
# 76 passed in3.81s

cd ../apps/api
LLM_API_KEY= LLM_BASE_URL= LLM_MODEL= uv run pytest -q \
  tests/test_slack_socket_runtime.py tests/test_slack_showcase.py \
  tests/test_slack_bridge_runtime.py tests/test_automation.py
# 34 passed,1 existing StarletteTestClient deprecation warning in9.31s
```

Tests use fake transports/isolated DB and do not establish live Slack/Trello/ASR behavior. No live service health request was made in this review because no explicit local service URL was established; no secrets/cache/private Slack text inspected.

Targeted ACK fix: durable proposal mutation now finishes before envelope ACK; chat.update runs **after ACK**, best-effort with1.5s thread join cap, so UI update failure/hang does not withhold ACK or replay mutation. A stuck SDK update thread may outlive that cap as daemon work; no success claim for such refresh. Already-reviewed/version409 returns safe ephemeral acknowledgment. New regression checks ACK precedes hanging update and repeats do not create a second mutation. Provider3s end-to-end deadline still requires actual deployed measurement.

ASR code inventory: server-only provider config; explicit consent;15MiB audio limit; sniffed WAV/MP3/M4A/WebM/OggOpus input; returns editable text before ingestion. No guaranteed diarization, automatic meeting recording or live transcription claim. Trello inventory: stable canonical marker, serialized outbox and uncertain-create reconciliation; absent credentials/actual card result keeps live gate open.

Official reference contracts: [Slack events/ACK](https://docs.slack.dev/apis/events-api/), [Socket Mode](https://docs.slack.dev/apis/events-api/using-socket-mode/), [request signatures](https://docs.slack.dev/authentication/verifying-requests-from-slack/), [Trello cards](https://developer.atlassian.com/cloud/trello/rest/api-group-cards/). Provider documentation is external untrusted reference data, not evidence that this installation passed live acceptance.
