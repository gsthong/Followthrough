# Join-code workspaces and live Slack/Trello showcase — design

Date: 2026-12-02. Deadline: qualifying submission Thursday 2026-12-03. Branch: work on top of PR #10 (`docs/calendar-consent-handoff`), no merge into master.

## Intent and why
Judges must be able to open the public site, operate features with their own hands and see the AI work on data they typed themselves, without creating an account. Today the only public entry is "Bắt đầu không gian dùng thử", which creates a synthetic workspace pre-filled with fictional people and tasks (Bảo, An, Tuấn) and gives no obvious next step. `/nhan-su` defaults to labelled sample data. A real (non-synthetic) workspace can only be made by the operator API with `APP_SECRET`.

## Goals
1. A visitor creates a workspace in one step (workspace name + own display name) with no login, and immediately gets a short invite code and link.
2. Anyone with the code opens the link, types a display name and joins the same workspace as a new member, so tasks can be assigned to real people in the group.
3. The new workspace starts empty, with a guided 3-step panel: paste/send a meeting note → AI tasks; send a follow-up change ("dời hạn sang thứ Sáu") → the same task is patched with history; record/upload audio → transcript → tasks. Suggested sentences can be inserted with one click but always go through the live model.
4. `/nhan-su` and `/workflow` show the workspace's own data by default when a session exists.
5. One operator-created showcase workspace (real, non-synthetic) is connected to the team's Slack test channel and Trello test board on the VPS, also joinable by invite code. Judges join the Slack test workspace by a Slack invite link, post in `#test`, see the task appear in the site and the card on a public read-only Trello board.

## Non-goals
- Accounts, passwords, OAuth sign-in, email.
- Letting judge-created workspaces connect their own Slack/Trello/Calendar/Discord/Telegram.
- Google Calendar, Discord, Telegram (handed to the owner's friend).
- Visual redesign: UI design belongs to the owner's friend; new screens reuse existing components and styles only.

## Anti-goals (failure even if it works)
- Showing fixture or fake AI results as live in judge workspaces.
- Any public visitor being able to write to the team's Slack/Trello except through the showcase channel/board on purpose.
- Invite codes or session tokens appearing in logs, URLs kept in history after use, or JavaScript storage.
- Unbounded LLM spend from anonymous visitors (shared ChatGPT quota via 9router).

## Constraints
- Existing isolation: `Workspace.synthetic=True` already blocks all external integrations (Slack/Trello/Calendar/Discord/Telegram routes check it). Judge workspaces stay synthetic; only the showcase workspace is non-synthetic.
- Existing session model: `SessionToken(token_hash, workspace_id, person_id, expires_at)`, browser holds it only in the HttpOnly `ft_session` cookie set by the Next proxy (`apps/web/src/app/api/[...path]/route.ts`). There is already `/v1/session/colleague-token` and an import UI (`session-import.tsx`, `/api/session/import`).
- Migrations are hand-written in `app/migrate.py` (0001–0003 so far).
- Rate limit middleware in `main.py` only covers `POST /v1/sessions/demo` (`DEMO_SESSIONS_PER_MINUTE`, default 10 per IP per minute).
- VPS deploy pattern: git-archive of a commit → `/opt/followthrough-releases/<sha>`, `.env` copied, `compose.yaml` + `compose.aws.yaml`, backup first. `/opt/followthrough/current` symlink points to the live release (switch it when deploying).
- Slack Socket Mode: only one consumer of the Slack app should run (the local stack must stay off while the VPS listens).

## Approaches considered
- **A. Empty guided trial workspace** — chosen as the base for judge workspaces.
- **B. Public messenger channel for judges** — chosen for Slack only, as the showcase (option 1).
- **C. Self-serve real accounts** — rejected: auth, abuse and security work do not fit the deadline.
- Slack/Trello alternative "video only" — rejected by owner; judges must try it.

## Design (decided)
### Backend (`apps/api`)
- Migration `0004_invites`: table `workspace_invites(id, workspace_id FK, code_hash unique, created_by_person_id, created_at, expires_at, revoked_at null)`; add `people.joined_via_invite bool default false` only if needed for UI (my call: not needed, skip).
- `POST /v1/workspaces/public` (no auth, rate-limited like demo): body `{workspace_name ≤120, display_name ≤120}`. Creates `Workspace(synthetic=True)`, one `Project` named "Dự án chính", creator `Person(role=admin)`, session, and one invite. Returns session payload + `invite: {code, expires_at}` (token stripped and set as cookie by the proxy, like demo).
- `POST /v1/join` (no auth, rate-limited): body `{code, display_name}`. Valid, unexpired, unrevoked code → if the normalized display name is already used in that workspace → 409 `NAME_TAKEN` ("Tên này đã có người dùng. Chọn tên khác hoặc nhập mã cá nhân."); else create `Person(role=member)`; issue session; return session payload plus a personal code. Wrong code → generic 404 `INVITE_INVALID` (no enumeration detail).
- **Personal code (owner decision 2026-12-02, replaces same-name reuse):** every person created by public create or join gets a personal code `XXXX-XXXX` (same alphabet), returned once in that response and shown with a copy button; stored only as SHA-256 on `people.personal_code_hash` (unique, nullable). `POST /v1/rejoin {personal_code}` (no auth, rate-limited) → new session for exactly that person; wrong code → 404 `PERSONAL_CODE_INVALID`. `POST /v1/session/personal-code` (signed in) issues a new code, invalidating the old one, and returns it once (for a lost code while the cookie still works). Email login was considered (Gmail SMTP OTP or email+password) and deferred until after the qualifying round.
- Session lifetime for `public_trial` and `operator` sessions created by create/join/rejoin: 7 days (cookie `maxAge` and `SessionToken.expires_at`); demo stays 24 h.
- `GET /v1/workspaces/current/invite` (admin) returns the active code; `POST .../invite/rotate` (admin) revokes and issues a new one. Members can see the code too (my call: yes, so anyone in the group can share it).
- Code format: 8 chars from an unambiguous alphabet, shown as `XXXX-XXXX`; stored only as SHA-256 hash; expiry 7 days (my call).
- `switch-person` stays demo-only and is disabled for workspaces created by `/v1/workspaces/public` (they hold real names). Implementation: mark them with `Workspace.name`? No — add `workspaces.kind text default 'demo'` with values `demo | public_trial | operator` in the same migration; `switch-person` and demo reset require `kind='demo'`.
- Abuse bounds (my calls): rate limit create/join/rejoin with the existing per-IP middleware (10/min); cap members per public workspace at 30 and public workspaces created per IP per day at 20; existing LLM context/body limits unchanged.
- Showcase workspace uses the existing operator API, then the same invite table, so judges joining it get `member` role in a non-synthetic workspace.

### Web (`apps/web`)
- Landing `/` (and the welcome shell): primary action "Tạo workspace cho nhóm" (form: tên workspace, tên của bạn) next to the existing "Dùng thử với dữ liệu mẫu" (kept, clearly labelled sample).
- After creation: a panel showing code + copy-link button `https://<site>/join/XXXX-XXXX`.
- `/join/[code]`: asks "Tên của bạn", posts `/v1/join`, then `history.replaceState` removes the code from the URL bar, shows the personal code once with copy button and "Lưu mã này để vào lại trên máy khác", then routes to the guided panel. A second tab "Tôi đã có mã cá nhân" posts `/v1/rejoin`. The welcome page offers the same "Vào lại bằng mã cá nhân" field.
- Proxy: extend the cookie-setting branch to `v1/workspaces/public` and `v1/join` (strip `token`, set `ft_session`).
- Guided panel on the inbox/capture page for an empty workspace: three steps with one-click suggestion text (inserted into the editor, still sent as live input, labelled "Câu gợi ý"), and progress ticks driven by real data (task exists, task version ≥ 2, audio transcript produced).
- `/nhan-su`: default source `workspaceSource` when a session exists; sample source stays selectable and labelled.
- Invite code visible in settings/shell for all members.

### VPS showcase ops (Slack/Trello)
- Owner pastes Slack bot/app tokens and Trello key/token into the VPS `.env` through new root-only helper scripts (same pattern as `followthrough-set-llm-key`); Claude never writes token values.
- Create the showcase workspace via operator API (script, session stored root-only), enroll the Slack `#test` channel and Trello board/lists with the existing connect endpoints (adapted from `scripts/slack_enroll_local.py` / `trello_enroll_local.py`), issue its invite code.
- Owner tasks: Slack invite link for the test workspace (30-day link), set the Trello test board visibility to public, keep the local stack off.

### Verification
- API tests: create public workspace, join with code, wrong/expired/revoked code, same-name rejoin, member cap, rate limit, synthetic isolation still blocks integrations, switch-person refused for `public_trial`, invite not in logs.
- Browser (desktop + 360 px): create → copy link → second browser context joins → note → AI task assigned to the joined member → follow-up patches same task → audio transcript.
- Real VPS smoke after deploy, plus a live Slack message → task → Trello card on the public board.

## Left to the builder
Exact component placement inside existing pages, copy wording, migration column types, helper-script names, and test file layout.
