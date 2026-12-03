# FOLLOWTHROUGH

**Từ hội thoại đến thực thi. Một cam kết, một định danh, nhiều nguồn.**

Active product replacing BEFORE. BEFORE remains recoverable on Gitbranch archive/before; its pipeline/tests do not describe this product. Authoritative spec and current observed state in docs/MASTER_SPECIFICATION.md and docs/PROJECT_STATE.md.

## Giám khảo dùng Hub

- Mở sản phẩm: https://followthrough.3-107-40-202.sslip.io/gioi-thieu
- Tham gia showcase bằng tên riêng: https://followthrough.3-107-40-202.sslip.io/join/2AX3-E8ER . Lưu mã cá nhân để vào lại; không cần API key, tài khoản Slack hay quyền quản trị.
- Vào Công việc và Inbox AI → Đã duyệt để xem task có nguồn và card đã đồng bộ. Vào Ghi nhận để gửi biên bản mới, xác nhận consent, theo dõi job và duyệt đề xuất theo quyền.
- Câu thử: `Nguyễn Thanh Hậu: Tôi nhận chuẩn bị bảng đối chiếu kết quả thử nghiệm, hạn ngày 10/12/2026.` Dùng tên thành viên có sẵn và ngày đầy đủ; nội dung mơ hồ phải làm rõ.
- Trello đang giới hạn tổ chức; nhóm dùng screen share khi giám khảo chưa có quyền. Không gian mới tạo độc lập không tự có kết nối Trello của nhóm. Hub không tự tạo tài khoản Slack.
- Chỉ dữ liệu hư cấu/được phép trong showcase dùng chung. Không gửi token, mật khẩu hoặc mã cá nhân lên chat. Nếu không đủ quyền duyệt, nhờ người phụ trách trình diễn.

[Hướng dẫn PDF một trang](submission/FOLLOWTHROUGH_User_Guide_A4.pdf) · [Bản văn bản](submission/HUONG_DAN_GIAM_KHAO.txt) · Liên hệ: gsthong869@gmail.com.

## What actually exists
Vietnamese Next.js hub and FastAPI/SQLAlchemy/PostgreSQL canonical task service. Persistent sources/jobs, proposals, exact quote evidence, task versions/history, manual locks, undo and transactional outbox. Separate durable extraction worker and Trello sink process. Slack signed event/shortcut/command adapter uses same DB/engine, not separate task store. Trello stable canonical-marker mapping/create/update/read/reconcile and configured Done-list pull.

**Current live external status (2026-12-03):** public test deployment at `https://followthrough.3-107-40-202.sslip.io/gioi-thieu` is reachable; `/api/ready` reports database and LLM configured. In the showcase workspace Slack and Trello are connected (Trello writes explicitly authorized) and ASR is configured; a live Vietnamese meeting transcript produced a grounded CREATE proposal, and its accepted task synced to Trello. Google Calendar, Discord and Telegram remain setup_required. Manual CRUD works without a model; fixed fictional lifecycle replays remain explicitly **DEMO_FIXTURE**. Known limit: due dates are date-only, so a time-of-day phrase such as `thứ 5 13h00` stays a clarification; the Trello board is org-visible pending owner action. Verified runbook: `docs/DEMO.md`.

## Local run
Requirements Node>=20.9/npm, uv/Python3.12, Docker for PostgreSQL16. No GPU/training/vectorDB/Redis required.

```sh
cd followthrough
make install
make db
make migrate
make dev
# Hub http://127.0.0.1:3100 ; API http://127.0.0.1:8100/docs
```

`make dev` runs API+durable extraction worker+web and stops all on Ctrl-C; DB persists in dedicated volume. Sink separately `cd apps/api && uv run python -m app.outbox_worker` only performs writes after verified non-demo connection + explicit writeauthorization. Use dockerstack below for all processes.

```sh
docker compose build api web
docker compose up -d --wait
# Stop services, KEEP persistent database volume:
docker compose down
```

Compose binds PostgreSQL5544/API8100/web3100 to127.0.0.1; defaultdatabasepasswordlocaldev is local-only, not cloudready. No rootvolume deletion. Beforepublic deployment requirestrongsecrets/auth/HTTPS/edgequotas/providerterms and ownerauthorization.

## Workflow to try
Start isolated synthetic workspace. Manualcreate/edit/complete/undo work without model. Open Ghi nhận, choose controlledscenario, run sourceevents and inspect durablejobprogress. Five-step API-docscenario CREATE→PATCHdate→LINK_EVIDENCE→blockedPATCH→reviewedCOMPLETE maintains oneUUID+fiveevidence/history. Retry same source event no duplicate; versioned stale mutation409; other sessioncannotreadtask. Every fixture is labeled. Edited customtext cannot use sampleprovider.

Transcript import txt/md/vtt/srt is reviewed text, not automatic meeting capture. Audio/mic/ASR/Meetautojoin unavailable until configured authorized implementation; no hiddenrecordings or fake streaming.

## Configuration and privacy
Copy .env.example to .env onlylocally; set realserver-side DATABASE_URL/APP_SECRET/LLMmodel/provider settings. Never commit dotenv, pastekeys intochat, or useinternalDSHcredentials. APP_SECRET>=32requiredforoperatorrealworkspaceprovisioning. Backendonlycredentials. HTTPOnlysameoriginproxy hidesbearertokenfromnormalbrowserresponses. Publicdemo sessionsisolated and cannotbindglobalSlack/Trellocredentials; realworkspacecreatedthroughprotectedoperatorAPI thenexistingtokenimport.

Unlike oldBEFOREstatelessapp, FOLLOWTHROUGH intentionallypersistsselectedsourceconversation/evidence/taskhistoryinPostgres. Explicitprocessingconsent, workspaceisolation, pause/disconnect and own-demo-reset. DeletionSlacksource marksquotesunavailable and invalidatespendingjobs/proposals; canonicalauditnotblindlydestroyed. DBbackups/vendorretentionseparate, do not promise universalerase. No rawbody/modelresponse/keylogs.

Details: docs/IMPLEMENTATION_CONTRACT.md, docs/INTEGRATIONS.md, docs/THREAT_MODEL.md, docs/FEATURE_MATRIX.md. Liveexternalchecks require authorizedsandboxaccountandactualtokens; emptyconfignotconnected. Slackminimumscope/membership limits documented connectorREADME; no personal account scraping.

## Verify

```sh
cd apps/api
TEST_DATABASE_URL=postgresql+psycopg://followthrough:localdev@127.0.0.1:5544/followthrough uv run pytest -q
uv run ruff check app tests
# Run PostgreSQL concurrency tests with extraction worker stopped to avoid global-queue test races.
cd ../../connectors
uv run --python 3.12 --group dev pytest -q
cd ../apps/web
npm run typecheck
npm run build
# Running API+extractionworker required; use bounded local demo quota60forbrowser suite.
npm run test:e2e
cd ../..
python3 scripts/smoke.py
```

See docs/TEST_REPORT.md for actualcounts/failures, not intendedcommands. Fixtureengine tests do not establish liveAIquality. RealLLMbenchmark notrunwithoutcredentials; no inventedaccuracyorcost. Semanticshortlistlexical+modelrelationnotembeddings; recurring/ambiguouscasesreview. Dateparserboundedexplicitphrases, ambiguousdatekeptunknown. TrelloremoteCASraceandsetupflowlimitsdisclosed. CI and production release are deployed at `a84498d`; merged checkpoint `69a21cf`; later feature checkpoint `45e1a40` adds per-person `.ics` export and an HR review queue but is not deployed; public deployment details in `docs/DEMO.md`.

## Licensing/reuse/AI tools
Next.js/React/TypeScript(MIT), FastAPI/Pydantic/SQLAlchemy(MIT), psycopg(LGPL3),httpx(BSD3),Uvicorn(BSD3),PostgreSQLlicense,Playwright(Apache2),uv(MIT/Apache2),pytest(MIT),Ruff(MIT). Exactlockfilesinappsandconnectors. NoofficialMoMologo/endorsement, no realcustomerdata. Fixturesauthoredfictional. ProductcodeassistedbyDeepSeekHarness(cx/gpt-6.1-solleadanddelegatedagents), reviewed/testednotassumedcorrect. No externalmodelbundled; operatorchoosescompatibleauthorizedAPI. Ownerhasnotselectedlicensefornewprojectcode; do notpubliclyrelicenseorpushwithoutpermission.
