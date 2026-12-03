# Join-code workspaces and live Slack/Trello showcase — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Judges create a workspace without login, share an invite code so others join as members, try live AI in an empty guided workspace, and see a real Slack→task→Trello flow in one showcase workspace.

**Architecture:** One new table `workspace_invites` and one new column `workspaces.kind` (`demo | public_trial | operator`) added by migration `0004_invites`. A new router `app/invites.py` owns public create, join, view and rotate. The Next proxy sets the HttpOnly `ft_session` cookie for the two new unauthenticated endpoints exactly as it does for demo login. Web adds a create form in `Welcome`, a `/join/[code]` page, an invite panel, a guided first-steps panel on `/`, capture prefill, and `/nhan-su` defaulting to live data.

**Tech Stack:** FastAPI + SQLAlchemy 2 + PostgreSQL 16 (sqlite in unit tests), Next.js App Router + TypeScript, Playwright, Docker Compose on AWS EC2.

**Spec:** `followthrough/docs/superpowers/specs/2026-12-02-join-code-workspaces-design.md`

## Global Constraints
- Work on branch `docs/calendar-consent-handoff` (PR #10). Never merge into master. Commit locally; push only when the owner says so.
- Judge workspaces are `synthetic=True`, `kind='public_trial'`; showcase is `synthetic=False`, `kind='operator'`; existing demo is `synthetic=True`, `kind='demo'`.
- Invite code: 8 chars from alphabet `ABCDEFGHJKMNPQRSTUVWXYZ23456789`, displayed `XXXX-XXXX`, looked up by SHA-256 of the normalized 8 chars, expires 7 days after creation. The formatted code is also kept in `code_display` so any member can re-share it (deviation from the spec's "hash only": a trial invite only grants entry to that one trial workspace, and members must be able to see it; never logged).
- Limits: per-IP 10 requests/min on `POST /v1/workspaces/public` and `POST /v1/join` (reuse `settings.demo_sessions_per_minute`); max 30 people per `public_trial` workspace; max 20 public workspaces per IP per UTC day (in-process counter, same middleware).
- `display_name` and `workspace_name`: strip, 1–120 chars. Names are unique per workspace by `casefold()` of the stripped name; joining with a taken name → 409 `NAME_TAKEN`.
- Personal code: same alphabet/format as invites, one per person created by create/join, returned once, stored only as SHA-256 in `people.personal_code_hash` (unique, nullable); `POST /v1/rejoin` restores that person; wrong → 404 `PERSONAL_CODE_INVALID`.
- Session lifetime for create/join/rejoin sessions: 7 days (168 h) in `SessionToken.expires_at` and cookie `maxAge`; demo stays `settings.session_ttl_hours`.
- Wrong, expired or revoked code → HTTP 404 `INVITE_INVALID` (same response for all three).
- Codes and session tokens never appear in logs or stay in the browser URL after use; session token only in HttpOnly cookie.
- UI reuses existing components/classes only (owner's friend owns visual design). Vietnamese UI copy, English code.
- Suggested sentences are inserted into the editor and sent as live input; never fixture mode.
- No Calendar/Discord/Telegram work (handed off).

## Review Focus
1. Two people join with the same display name → second gets 409 `NAME_TAKEN`, and the first person's personal code still restores them on a new device (test `test_join_name_taken_and_rejoin`).
2. Joining a workspace that is `kind='demo'` or `kind='operator'` without an invite row → 404, and a demo workspace never gets an invite (test `test_demo_workspace_has_no_invite`).
3. Member of `public_trial` calls `/v1/session/switch-person` or demo reset → 403 (test `test_public_trial_blocks_switch_and_reset`).
4. `public_trial` workspace still blocked from Slack/Trello connect (synthetic guard) (test `test_public_trial_cannot_connect_trello`).
5. Code pasted with spaces/lowercase/dash variations (`k7q4 mx2a`, `K7Q4-MX2A`) joins the same workspace (test `test_code_normalization`).

---

### Task 1: Invite model, migration and service functions

**Files:**
- Modify: `followthrough/apps/api/app/db.py` (add `Workspace.kind`, class `WorkspaceInvite`)
- Modify: `followthrough/apps/api/app/migrate.py` (block `0004_invites`)
- Create: `followthrough/apps/api/app/invites.py` (service functions now, routes in Task 2)
- Modify: `followthrough/apps/api/app/auth.py` (`create_demo` sets `kind='demo'`; `session_payload` adds `"kind"`)
- Modify: `followthrough/apps/api/app/operator_routes.py` (operator workspace `kind='operator'`)
- Test: `followthrough/apps/api/tests/test_invites.py`

**Interfaces:**
- Produces: `Workspace.kind: Mapped[str] = mapped_column(String(20), default="demo")`
- Produces: `class WorkspaceInvite(Base)` table `workspace_invites`: `id String(36) pk uid`, `workspace_id FK workspaces.id index`, `code_hash String(64) unique` (lookup key), `code_display String(9)` (formatted plain code so members can re-share it; the workspace is a public trial, so the code is not a credential beyond that workspace), `created_by_person_id FK people.id`, `created_at DateTime(tz) default now`, `expires_at DateTime(tz)`, `revoked_at DateTime(tz) nullable`
- Produces in `app/invites.py`:
  - `normalize_code(raw: str) -> str | None` — uppercase, drop spaces/dashes, return 8-char string if all chars in alphabet else None
  - `format_code(code: str) -> str` — `"XXXX-XXXX"`
  - `issue_invite(db, workspace: Workspace, person: Person) -> tuple[WorkspaceInvite, str]` — revokes active invites of the workspace, returns new row and raw 8-char code
  - `find_invite(db, raw: str) -> WorkspaceInvite | None` — active, unexpired only
  - `create_public_workspace(db, workspace_name: str, display_name: str) -> dict` — returns `session_payload(...) | {"token": str, "invite": {"code": "XXXX-XXXX", "expires_at": iso}}`; project name `"Dự án chính"`; creator `role="admin"`; no seed
  - `join_workspace(db, raw_code: str, display_name: str) -> dict` — returns `session_payload(...) | {"token": str, "personal_code": "XXXX-XXXX"}`; raises `HTTPException(404, "INVITE_INVALID")`, `HTTPException(409, "NAME_TAKEN")`, `HTTPException(409, "WORKSPACE_FULL")` at 30 people
  - `rejoin(db, raw_personal_code: str) -> dict` — returns `session_payload(...) | {"token": str}`; raises `HTTPException(404, "PERSONAL_CODE_INVALID")`
  - `issue_personal_code(db, person: Person) -> str` — sets `person.personal_code_hash`, returns formatted code (create_public_workspace also returns `"personal_code"` for the creator)
  - `new_session(db, workspace, person, hours: int) -> str` — shared helper creating `SessionToken`, returns raw token; `create_demo` calls it with `settings.session_ttl_hours`, public create/join/rejoin with 168
- Produces: `Person.personal_code_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)` (migration 0004: `ALTER TABLE people ADD COLUMN IF NOT EXISTS personal_code_hash VARCHAR(64)` + unique index)
- Session payload gains `"kind": workspace.kind`.

- [ ] **Step 1: Write failing tests** in `tests/test_invites.py` using `create_engine("sqlite://")` + `Base.metadata.create_all` like `test_calendar_oauth.py`:
  - `test_create_public_workspace_empty_with_invite`: result `kind == "public_trial"`, `synthetic is True`, no `Task` rows, one `Person` role admin, `invite["code"]` matches `^[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}$`, stored `code_hash != code`.
  - `test_join_creates_member_and_session`: join with code → new person role `member`, same workspace id, token resolves via `db.get(SessionToken, token_hash(token))`.
  - `test_join_name_taken_and_rejoin`: join `"Lan"` → personal code returned; join `" lan "` → 409 `NAME_TAKEN`; `rejoin(code)` → same person id, new token; expires_at ≈ now + 168 h.
  - `test_personal_code_not_stored_plain`: no column of the people row equals the formatted or normalized code.
  - `test_code_normalization`: lowercase with space and dash variants all join.
  - `test_invalid_expired_revoked_all_404`: unknown code, `expires_at` in past, after `issue_invite` rotation the old code → each raises 404 `INVITE_INVALID`.
  - `test_workspace_full_409`: 29 joins succeed after the creator, 30th distinct name raises 409.
  - `test_demo_workspace_has_no_invite`: `create_demo` result `kind == "demo"` and no `WorkspaceInvite` rows.
- [ ] **Step 2: Run and verify failure**
  Run: `wsl -d Ubuntu -- docker run --rm -v /mnt/d/thanhhau/Momo_hackathon/momebeo/followthrough:/src -w /src/apps/api ghcr.io/astral-sh/uv:python3.12-bookworm uv run pytest -q tests/test_invites.py`
  Expected: FAIL, `ModuleNotFoundError: app.invites` / import errors.
- [ ] **Step 3: Implement** model, migration block `0004_invites` (`Base.metadata.create_all` for the new table; on PostgreSQL `ALTER TABLE workspaces ADD COLUMN IF NOT EXISTS kind VARCHAR(20) NOT NULL DEFAULT 'demo'` then `UPDATE workspaces SET kind='operator' WHERE synthetic = false`; update the final print to list 0004), and the service functions. Use `secrets.choice` over the alphabet; hash with `hashlib.sha256(code.encode()).hexdigest()`.
- [ ] **Step 4: Run tests** (same command) → PASS; also run `uv run pytest -q tests/test_calendar_oauth.py tests/test_workflow.py` → PASS (create_demo refactor did not break callers).
- [ ] **Step 5: Commit** `git add followthrough/apps/api && git commit -m "Add workspace invites model, migration and join service"`

### Task 2: Public API routes, rate limits and demo-only guards

**Files:**
- Modify: `followthrough/apps/api/app/invites.py` (add `router`)
- Modify: `followthrough/apps/api/app/main.py` (include router; middleware limits for the two paths; `switch_person` and demo reset require `kind == "demo"`)
- Test: `followthrough/apps/api/tests/test_invites.py` (route tests with `fastapi.testclient.TestClient` and dependency override of `get_db` to the sqlite session)

**Interfaces:**
- Consumes: Task 1 functions.
- Produces routes:
  - `POST /v1/workspaces/public` body `PublicWorkspaceCreate{workspace_name: str, display_name: str}` (`extra="forbid"`) → 201 `create_public_workspace(...)`
  - `POST /v1/join` body `JoinInput{code: str (max 20), display_name: str}` → 201 `join_workspace(...)`
  - `GET /v1/workspaces/current/invite` (any member of `public_trial` or `operator`; `demo` → 403 `INVITE_NOT_AVAILABLE`) → `{"code": "XXXX-XXXX" | null, "expires_at": iso | null, "can_rotate": bool}` from the active row's `code_display`; `null` when none is active.
  - `POST /v1/workspaces/current/invite/rotate` (admin only) → same shape with new code.
  - `POST /v1/rejoin` body `RejoinInput{personal_code: str (max 20)}` → 201 `rejoin(...)`
  - `POST /v1/session/personal-code` (signed in, `kind != "demo"`) → 201 `{"personal_code": "XXXX-XXXX"}` (old code invalid)
- Rate-limited path set becomes `{"/v1/sessions/demo", "/v1/workspaces/public", "/v1/join", "/v1/rejoin"}`.

- [ ] **Step 1: Write failing route tests:**
  - `test_public_routes_roundtrip`: POST public → 201 with `token`; GET invite with `Authorization: Bearer <token>` returns same code; POST join with that code → 201 and different person id.
  - `test_public_trial_blocks_switch_and_reset`: with a public_trial admin token, `POST /v1/session/switch-person` → 403 `DEMO_SCOPE_REQUIRED`; `POST /v1/workspaces/{id}/demo/reset` → 403.
  - `test_public_trial_cannot_connect_trello`: `POST /v1/integrations/trello/connect` with public_trial token → 403 (existing synthetic guard).
  - `test_rotate_admin_only`: member token → 403 `ADMIN_REQUIRED`; admin → new code, old code join → 404.
  - `test_public_create_rate_limited`: 11 rapid POSTs from TestClient → last one 429 `RATE_LIMIT` (set `settings.demo_sessions_per_minute=10` via monkeypatch).
- [ ] **Step 2: Run and verify failure** (Task 1 command with `tests/test_invites.py`) → FAIL 404 for new routes.
- [ ] **Step 3: Implement** router, include in `main.py`, extend middleware condition to the set `{"/v1/sessions/demo", "/v1/workspaces/public", "/v1/join"}`, add per-IP daily counter for `/v1/workspaces/public` (dict keyed `(ip, utc_date)`, 20 max → 429 `RATE_LIMIT`), change the two demo guards to `context["workspace"].kind != "demo"`.
- [ ] **Step 4: Run full API suite:** `... uv run pytest -q` (sqlite) → all PASS except tests needing `TEST_DATABASE_URL` (skipped); `uv run ruff check app tests` → clean.
- [ ] **Step 5: Commit** `git commit -am "Expose public workspace, join and invite routes with limits"` (add new files explicitly).

### Task 3: Web proxy, create form, join page and invite panel

**Files:**
- Modify: `followthrough/apps/web/src/app/api/[...path]/route.ts` (cookie branch for `v1/workspaces/public`, `v1/join`, `v1/rejoin` with `maxAge` 7 days; allow these without existing cookie; demo keeps 24 h)
- Modify: `followthrough/apps/web/src/lib/api.ts` (`Session.kind?: 'demo' | 'public_trial' | 'operator'`; type `Invite = { code: string | null; expires_at: string | null; can_rotate: boolean }`)
- Modify: `followthrough/apps/web/src/components/workspace.tsx` (`createWorkspace(workspaceName, displayName)`, `join(code, displayName)` returning boolean, both then `refresh()`)
- Modify: `followthrough/apps/web/src/components/shell.tsx` (Welcome form; persona select and reset only when `kind === 'demo'`; replace "Mã đồng nghiệp" with "Mã mời" button opening `InvitePanel` when `kind !== 'demo'`)
- Create: `followthrough/apps/web/src/components/invite-panel.tsx` (shows `XXXX-XXXX`, copy link `${location.origin}/join/XXXX-XXXX`, rotate button for admin)
- Create: `followthrough/apps/web/src/app/join/[code]/page.tsx` (bare route: name input, submit, then `history.replaceState(null,'','/')` and `router.push('/')`)
- Modify: `shell.tsx` `bareRoutes` to include paths starting with `/join/`
- Test: `followthrough/apps/web/tests/join-code.spec.ts`

**Interfaces:**
- Consumes: Task 2 routes and response shapes.
- Produces: `useHub().createWorkspace(name: string, displayName: string): Promise<boolean>`, `useHub().join(code: string, displayName: string): Promise<boolean>`, `<InvitePanel onClose={() => void} />`.

Copy (exact): Welcome primary button "Tạo workspace cho nhóm"; fields "Tên workspace", "Tên của bạn"; secondary button keeps "Mở không gian dùng thử" with caption "Dữ liệu mẫu"; welcome field "Vào lại bằng mã cá nhân"; invite panel title "Mời người khác vào workspace" plus section "Mã cá nhân của bạn" with button "Tạo mã cá nhân mới"; join page title "Tham gia workspace", tab "Tôi đã có mã cá nhân"; after create/join a dialog "Lưu mã cá nhân này để vào lại trên máy khác" showing the code with copy button; errors: invite 404 "Mã mời không đúng hoặc đã hết hạn.", `NAME_TAKEN` "Tên này đã có người dùng. Chọn tên khác hoặc nhập mã cá nhân.", `WORKSPACE_FULL` "Workspace đã đủ 30 người.", `PERSONAL_CODE_INVALID` "Mã cá nhân không đúng."

- [ ] **Step 1: Write failing Playwright test** `join-code.spec.ts` against running API+web (like `collaboration.spec.ts`): context A creates workspace "Nhóm giám khảo" as "Lan" → reads code from invite panel → context B opens `/join/<code>` → enters "Minh" → lands on `/` with workspace name visible and URL `/`; context A `/nhan-su` people include "Minh" after reload; persona select absent; context B's shown personal code, entered in a fresh context C via "Vào lại bằng mã cá nhân", opens the workspace as "Minh"; context C joining with name "minh" shows the `NAME_TAKEN` message.
- [ ] **Step 2: Run and verify failure:** `cd followthrough/apps/web && npx playwright test tests/join-code.spec.ts` (with local stack up per memory: WSL Docker compose + local 9router) → FAIL.
- [ ] **Step 3: Implement** the files above.
- [ ] **Step 4: Verify:** `npm run typecheck` PASS, `npm run build` PASS, the spec PASS on desktop and mobile projects, and `tests/onboarding-navigation.spec.ts tests/session-import.spec.ts` still PASS.
- [ ] **Step 5: Commit** `git commit -m "Add no-login workspace creation, join page and invite panel"` (add new files).

### Task 4: Guided first steps, capture prefill and live HR default

**Files:**
- Create: `followthrough/apps/web/src/components/first-steps.tsx`
- Modify: `followthrough/apps/web/src/app/page.tsx` (render `<FirstSteps/>` at top when `kind === 'public_trial' || kind === 'operator'`)
- Modify: `followthrough/apps/web/src/app/capture/page.tsx` (read `?goi-y=1|2|3`: 1 → manual mode text S1, 2 → manual mode text S2 with the first task title substituted, 3 → meeting mode with audio panel focused; show tag "Câu gợi ý"; `fixture` stays false)
- Modify: `followthrough/apps/web/src/app/nhan-su/page.tsx` (default source `workspaceSource` when `hub.session` exists, else `sampleSource`)
- Test: `followthrough/apps/web/tests/first-steps.spec.ts`

**Interfaces:**
- Consumes: `useHub()` (`session.kind`, `tasks`, `people`), Task 3.
- Produces: `<FirstSteps/>` with three steps whose done state is computed from data: step 1 done when any task exists; step 2 done when any task has `version >= 2`; step 3 done when any source event has provider `audio` or the capture page reported a transcript in this session (use the source list from hub if available; else leave undone — no fake ticks).

Exact suggestion texts (people names filled from `hub.people`, first two members, fallback "Lan"/"Minh"):
- S1: `"{A}: {B} chuẩn bị slide báo cáo tiến độ, hạn thứ Sáu tuần này nhé.\n{B}: Ok mình nhận, thứ Sáu gửi nhóm."`
- S2: `"{B}: Slide báo cáo tiến độ mình xin dời sang thứ Hai tuần sau nhé.\n{A}: Ok, dời sang thứ Hai."`

- [ ] **Step 1: Write failing Playwright test** `first-steps.spec.ts`: create workspace → `/` shows three steps unchecked → click step 1 → `/capture` textarea contains "slide báo cáo tiến độ" and no `DEMO_FIXTURE` tag → (live LLM test gated by existing `LIVE_AI_E2E=1` env like `live-assistant.spec.ts`) submit → step 1 checked; then step 2 → same task id version 2 in `/tasks` detail history. Non-live part asserts prefill and unchecked state; `/nhan-su` shows source "workspace" selected for a session.
- [ ] **Step 2: Run and verify failure** (same command as Task 3 with this spec) → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Verify** typecheck/build PASS; spec PASS (non-live) and with `LIVE_AI_E2E=1` against local 9router PASS; `tests/landing-hr.spec.ts` still PASS (update its expectation only if it asserted the sample default for signed-in users).
- [ ] **Step 5: Commit** `git commit -m "Guide empty workspaces with live first steps and default HR to live data"`.

### Task 5: Deploy the new commit to the VPS

**Files:** none in repo except `followthrough/docs/PROJECT_STATE.md`.

- [ ] **Step 1:** On VPS, back up: `pg_dump -Fc` to `/opt/followthrough-backups/<UTC>/followthrough.dump`, copy `/opt/followthrough/current/followthrough/.env`, tag images `pre-<sha>-<UTC>`.
- [ ] **Step 2:** `git archive <sha> .dockerignore followthrough` → upload → extract to `/opt/followthrough-releases/<sha>`, copy live `.env` (from `/opt/followthrough/current`), verify `cmp` of env, `compose config --services` lists 7 services.
- [ ] **Step 3:** `docker compose -f compose.yaml -f compose.aws.yaml build api web` (background), then `up -d --no-build --remove-orphans`; api log shows `0004_invites` applied; `ln -sfn /opt/followthrough-releases/<sha> /opt/followthrough/current`.
- [ ] **Step 4:** Public checks: all 14 previous routes + `/join/AAAA-AAAA` return 200; create workspace via `POST /api/v1/workspaces/public` → join with code in a second cookie jar → both see same workspace; LIVE_AI smoke and ASR smoke as before; no errors in 5 min of logs; task count not lower than before.
- [ ] **Step 5:** Append a dated section to `PROJECT_STATE.md` with commands/results; commit `git commit -am "Record join-code release on VPS"`.

### Task 6: Live Slack/Trello showcase workspace on the VPS

**Files:**
- Create on VPS only (root 700): `/usr/local/sbin/followthrough-set-slack-trello` (prompts `SLACK_BOT_TOKEN` xoxb-, `SLACK_APP_TOKEN` xapp-, hidden; `TRELLO_API_KEY`, `TRELLO_TOKEN` hidden; `TRELLO_BOARD_ID`, `TRELLO_LIST_ID`, `TRELLO_DONE_LIST_ID`, `TRELLO_WRITE_AUTHORIZED=true`; validates prefixes; backs up `.env`; recreates api/worker/automation/sink)
- Create on VPS only: `/usr/local/sbin/followthrough-showcase` (operator-creates workspace "FOLLOWTHROUGH Showcase" / project "Slack #test" once, stores session root-only, calls existing `/v1/integrations/slack/connect` with `team_id`, `channel_id`, `user_id` and `/v1/integrations/trello/connect` with board/list ids as in `scripts/slack_enroll_local.py` and `scripts/trello_enroll_local.py`, then issues an invite via `issue_invite` through `POST /v1/workspaces/current/invite/rotate`, prints only the invite code)

- [ ] **Step 1:** Confirm local stack and local Slack Socket Mode listener are stopped (`wsl -d Ubuntu -- docker ps` shows no followthrough containers).
- [ ] **Step 2:** Owner runs `sudo /usr/local/sbin/followthrough-set-slack-trello` in a terminal tab and pastes values; script prints `auth.test ok` (Slack) and Trello `GET /1/boards/<id>` 200.
- [ ] **Step 3:** Owner (or Claude, with team/channel/board ids already in the repo scripts) runs `sudo /usr/local/sbin/followthrough-showcase`; output: invite code; automation log shows Socket Mode connected.
- [ ] **Step 4:** Live check: owner posts in `#test` "Minh làm checklist demo trước thứ Sáu nhé" → within 90 s a task appears in the showcase workspace (join with the code in a browser) and one card on the Trello board; reply in thread shows result.
- [ ] **Step 5:** Owner sets the Trello board to public view and creates a Slack invite link; record both URLs (not secrets) and the showcase invite code in `PROJECT_STATE.md`; commit.

## Execution order if time runs out
Task 1 → 2 → 3 → 5 (deploy) → 4 → 5 again → 6. A deploy after Task 3 already gives judges create/join.
