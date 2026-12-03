# Live judge demo — verified showcase baseline

Verified on **2026-12-03** against the public deployment. This replaces the earlier
"public URL not deployed" demo note. Everything below is observed product state, not a
fixture replay. The only fictional content is the test conversation itself.

## What is live

- Public Hub: **https://followthrough.3-107-40-202.sslip.io**
- Product release on the VPS: `a84498d`. Later product code through `45e1a40`
  (per-person calendar, HR review queue) is merged but **not deployed**; see below.
- `/api/ready`: HTTP 200, `database=true`, `llm_configured=true`,
  `model_status=LIVE_CONFIGURED`.
- Showcase workspace: `48a504f0-8633-43d8-a481-ec32b487eb41`
- Project: `2f9696d1-4dea-431c-8259-10fd2e8fbed7`
- Join code: `2AX3-E8ER` (expires 2027-01-01; member role only)
- Slack: connected to channel `C0CMSBBR23H`
- Trello: connected with write authorization to board `6b0e2993614f9e7cde9659f2`
  (`FOLLOWTHROUGH Test`)
- ASR: configured. Discord, Telegram and Google Calendar are **not** connected.

The Trello board is currently `org` visibility, so external judges cannot open it
directly. Either the owner switches it to public read-only, or the demo uses screen
share. Do not claim it is publicly viewable.

## Merged after the live release — not on the public URL yet

Commit `45e1a40` adds, and CI verifies, these source-level features:

- `GET /api/v1/calendar/ics?person_id=<workspace-person-id>` returns only that
  person's non-cancelled tasks with due dates. Today shows `Lịch nhóm (.ics)` and
  `Lịch của tôi`; `/tasks` mirrors the owner filter into a `Lịch của <tên>` link; each
  HR person card has a `Lịch` link in workspace mode.
- `/nhan-su` adds a read-only `Chờ HR duyệt` queue from pending proposals, with a
  `Duyệt trong Hộp thư` link to `/inbox`. It never approves automatically.

These changes are **not in release `a84498d`**. Do not click those buttons during a
live judging session until the owner restores SSH and redeploys. Google Calendar OAuth,
SMTP, and automatic email invites are still not implemented; the `.ics` file is a manual
export, and Google Calendar remains `setup_required`.

## Five-minute demo path (verified)

1. **Open Today.** Show 2 open tasks, both with owner, due date, evidence count and
   Trello sync state. The two tasks are:
   - `Chốt checklist demo` — 2 evidence items, version 3, synced to
     `https://trello.com/c/zCX7TREa/3-ch%E1%BB%91t-checklist-demo`
   - `Gửi bản tổng kết demo cho ban giám khảo` — 1 evidence item, version 1, synced to
     `https://trello.com/c/FU7AHCf6/4-g%E1%BB%ADi-b%E1%BA%A3n-t%E1%BB%95ng-k%E1%BA%BFt-demo-cho-ban-gi%C3%A1m-kh%E1%BA%A3o`
2. **Open Inbox and select the `Đã duyệt` tab.** Show the accepted `CREATE` proposal for
   `Gửi bản tổng kết demo cho ban giám khảo` with the exact Vietnamese quote, owner and
   due date. The proposal was produced by a real worker job with `model_status=LIVE_AI`
   (job `5b3039b8-569a-4af7-8285-bd89a3fdcb8e`), not a fixture.
3. **Open the task timeline.** Show the evidence-backed `CREATE` event and the
   `manual` correction event on `Chốt checklist demo`. Explain that the manual
   correction is labelled manual, not disguised as AI.
4. **Open Trello (screen share or public board).** Show the same two cards, each with
   its canonical marker `[FOLLOWTHROUGH:<task-uuid>]`, and confirm the due dates.
   The board has 4 cards from 4 canonical tasks across 3 test workspaces; the two
   above belong to this showcase workspace.
5. **Optional live capture.** From the Hub, open `/capture`, paste a short authorized
   transcript with a distinct deliverable, a verified person and a full
   `DD/MM/YYYY` date, tick consent, and submit. Watch the durable job; then approve
   the grounded proposal in `/inbox`. Confirm the new canonical task and its Trello
   card. This is the same path that produced the verified task above. Do not use a
   relative time-of-day phrase for the live run.

## Optional live Slack track

Only if a mapped human account is available. The bot cannot impersonate a human, and
bot messages are intentionally ignored by the bridge. Verify this exact message before
judges arrive:

```text
Mình sẽ chuẩn bị video demo 3 phút trước ngày 09/12/2026.
```

Post it from the Slack account mapped to the intended owner in channel `C0CMSBBR23H`.
Wait for the bot acknowledgement, approve the proposal in `/inbox`, then confirm the
same canonical task and Trello card. If the result is a clarification instead of a
`CREATE`, use the Hub capture path above; do not force an approval or claim a live
Slack mutation that did not happen.

## What not to claim

- Do not claim the Slack `thứ 5 13h00` deadline change auto-updated the task. The
  current `Task.due_date` stores a date, not a time; that source produced a `PATCH`
  proposal with an empty patch and a due-date clarification. Accepting it linked
  evidence but did not change the due date; the verified correction was manual.
- Do not claim the Trello board is public, judge-writable, or two-way webhook-synced.
  The verified path is explicit write authorization plus outbox sync; Done-list pull
  is a separate configured path.
- Do not claim Google Calendar, Discord or Telegram are live. They report
  `setup_required`.
- Do not claim ASR speaker diarization or automatic meeting recording. ASR is
  configured, and transcript import is the verified path used here.
- Do not present the 4-card board as 4 tasks from this workspace. It contains cards
  from other test workspaces too; use the canonical markers.
- Do not claim the public deployment has per-person calendar links or the HR review
  queue. They are merged in `45e1a40` after the deployed release and need a redeploy.
  There is one shared Trello board, not a separate board per person.

## Reproduce the verified evidence

```sh
BASE=https://followthrough.3-107-40-202.sslip.io
curl -sS "$BASE/api/ready"
# authenticated browser/API checks were run with a member session cookie; never commit it
```

Recorded task/proposal/source IDs and the exact quote are in
`docs/PROJECT_STATE.md` and `evaluation/live_meeting_multitask.json`. The showcase
meeting job itself was submitted through the public API with explicit
`consent_to_process:true` and `fixture_mode:false`.
