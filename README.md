# FOLLOWTHROUGH

**Từ hội thoại đến thực thi. Một cam kết, một định danh, nhiều nguồn.**

Active product is **FOLLOWTHROUGH**, not the old BEFORE anti-fraud pipeline. Detailed setup, architecture, actual capabilities and limitations: [FOLLOWTHROUGH README](followthrough/README.md). Current evidence: [PROJECT_STATE](followthrough/docs/PROJECT_STATE.md), [TEST_REPORT](followthrough/docs/TEST_REPORT.md), [integration runbook](followthrough/docs/INTEGRATIONS.md).

## Dành cho giám khảo: mở Hub và thử ngay

Sản phẩm: https://followthrough.3-107-40-202.sslip.io/gioi-thieu

Vào không gian trình diễn: https://followthrough.3-107-40-202.sslip.io/join/2AX3-E8ER

1. Nhập tên riêng để tham gia với quyền thành viên; lưu mã cá nhân để vào lại. Không cần API key, mật khẩu hay tài khoản Slack. Không chia sẻ mã cá nhân.
2. Vào **Công việc**, mở “Gửi bản tổng kết demo cho ban giám khảo”, xem owner, hạn, bằng chứng, lịch sử và trạng thái Trello. Vào **Inbox AI → Đã duyệt** để đối chiếu đề xuất đã xác nhận.
3. Vào **Ghi nhận**, dán biên bản ngắn với người đã tồn tại và ngày đầy đủ, tick đồng ý xử lý, gửi một lần rồi theo dõi job. Ví dụ: `Nguyễn Thanh Hậu: Tôi nhận chuẩn bị bảng đối chiếu kết quả thử nghiệm, hạn ngày 10/12/2026.`
4. Trong **Inbox AI**, kiểm tra câu nguồn và dữ liệu trước khi duyệt. Nếu không đủ quyền, nhờ người phụ trách trình diễn duyệt. Chờ task báo đã đồng bộ rồi đối chiếu card Trello; queued không phải synced.
5. Xem **Luồng công việc / Nhân sự** để theo dõi tổng hợp. Đây là dữ kiện công việc, không tự chấm năng lực nhân viên.

Hub và Slack là hai danh tính riêng. Giám khảo thử Hub không cần join Slack; Slack trực tiếp cần lời mời và tài khoản riêng. Board Trello đang giới hạn tổ chức: dùng screen share nếu chưa được cấp quyền. Không nhập dữ liệu nhạy cảm vào showcase dùng chung.

Nếu mã mời không còn hợp lệ: liên hệ nhóm hoặc tạo không gian mới từ trang chủ; không gian mới không tự được gắn Trello của nhóm. Liên hệ: gsthong869@gmail.com.

Hướng dẫn một trang: [PDF](followthrough/submission/FOLLOWTHROUGH_User_Guide_A4.pdf) · [Văn bản](followthrough/submission/HUONG_DAN_GIAM_KHAO.txt) · [Runbook và giới hạn](followthrough/docs/DEMO.md).

## Run current product

```sh
cd followthrough
docker compose build api web
docker compose up -d --wait
```

Local hub: **http://127.0.0.1:3100**. API/OpenAPI: **http://127.0.0.1:8100/docs**. PostgreSQL, API, durable extraction worker, Trello sink and web share one canonical database/pipeline.

Public test deployment: **https://followthrough.3-107-40-202.sslip.io/gioi-thieu** (release `a84498d`, verified 2026-12-03; later feature checkpoint `45e1a40` is merged but not deployed). Five-minute judge flow and exact verified IDs: [DEMO](followthrough/docs/DEMO.md).

Root commands now target FOLLOWTHROUGH:

```sh
make install
make db
make migrate
make dev
make test
make smoke
make benchmark
make package
```

## Truthful operating modes
- Manual task CRUD/review/undo and isolated sample workspace work without external accounts.
- Exact fictional lifecycle scenarios are **DEMO_FIXTURE**, not live AI.
- Custom conversation AI needs owner-configured LLM_BASE_URL/LLM_MODEL/LLM_API_KEY; missing configuration is reported, never replaced with fake success.
- Slack signed events/shortcuts and Trello adapters share the canonical service. Tests with fake HTTP are not proof of installed/live Slack/Trello. Owner credentials, consent and operator resource grant required for external actions.
- Audio ASR, live meeting capture and public cloud availability are not claimed without actual configuration/verification.

## Recovery and repository layout
New code: `followthrough/apps/api`, `followthrough/apps/web`, `followthrough/connectors`. Authoritative supplied spec: `followthrough/docs/MASTER_SPECIFICATION.md`. BEFORE recoverable at Git branch **archive/before**, commit **c684bd5**. Legacy root backend/frontend/data/evaluation/submission remain historical only and are not used by current commands or included in FOLLOWTHROUGH source release. No force reset or deletion of previous history.

Current private remote exists; rebuilding locally does not imply newly authorized public publication or cloud deployment. Secrets/recordings/private user data must never be committed. See active product README for dependency licenses, DeepSeek Harness coding assistance and external model/provider disclosure.
