"""Authenticated canonical hub. Production migrations run explicitly before startup."""

import asyncio
import ipaddress
import logging
import secrets
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from followthrough_connectors.slack import make_slack_router
from sqlalchemy import select, text
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.analytics import router as analytics_router
from app.assistant import router as assistant_router
from app.audio import router as audio_router
from app.auth import create_demo, current, session_payload, token_hash
from app.calendar_routes import router as calendar_router
from app.config import settings
from app.db import (
    Decision,
    Evidence,
    Job,
    Person,
    Project,
    Proposal,
    SessionLocal,
    SessionToken,
    SourceEvent,
    Task,
    TaskEvidence,
    get_db,
    now,
)
from app.dependency_routes import router as dependency_router
from app.discord_bot import router as discord_router
from app.events_stream import router as events_stream_router
from app.exports import router as exports_router
from app.integration_bridge import SlackBridge
from app.integration_bridge import router as slack_setup_router
from app.invites import router as invites_router
from app.minutes import router as minutes_router
from app.ocr import router as ocr_router
from app.operator_routes import router as operator_router
from app.project_graph import router as project_graph_router
from app.schemas import (
    AcceptInput,
    IngestInput,
    MutationInput,
    PersonCreate,
    ProjectCreate,
    SettingsInput,
    SwitchPersonInput,
    TaskCreate,
    VersionInput,
)
from app.serialize import (
    evidence_json,
    job_json,
    proposal_json,
    source_events_json,
    task_detail,
    task_json,
    tasks_json,
    workspace_json,
)
from app.team_brief import router as team_brief_router
from app.telegram_bot import router as telegram_setup_router
from app.trello_routes import router as trello_setup_router
from app.workflow import create_task, mutate, scoped, undo

logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    worker_task = None
    if settings.embed_workers:
        from app.outbox_worker import run_once as outbox_run_once
        from app.worker import run_once as worker_run_once

        async def _embedded_loop():
            while True:
                try:
                    did_work = await asyncio.to_thread(worker_run_once)
                    did_outbox = await outbox_run_once()
                except asyncio.CancelledError:
                    raise
                except Exception:
                    did_work, did_outbox = False, False
                if not did_work and not did_outbox:
                    await asyncio.sleep(settings.worker_poll_seconds)

        worker_task = asyncio.create_task(_embedded_loop())
    try:
        yield
    finally:
        if worker_task is not None:
            worker_task.cancel()
            try:
                await worker_task
            except asyncio.CancelledError:
                pass


app = FastAPI(title="FOLLOWTHROUGH", version="0.1.0", lifespan=lifespan)


def safe_error(status, code, request_id):
    messages = {
        401: "Phiên đăng nhập không hợp lệ hoặc đã hết hạn.",
        403: "Bạn chưa cho phép thao tác này.",
        404: "Không tìm thấy dữ liệu trong không gian hiện tại.",
        409: "Dữ liệu đã thay đổi hoặc có xung đột. Hãy tải lại và kiểm tra.",
        422: "Dữ liệu chưa hợp lệ. Hãy kiểm tra các trường nhập.",
        429: "Đã đạt giới hạn yêu cầu. Hãy thử lại sau.",
        503: "AI chưa được cấu hình hoặc dịch vụ chưa sẵn sàng. Bạn vẫn có thể tạo công việc thủ công.",
    }
    return JSONResponse(
        {
            "error": {
                "code": code,
                "message": messages.get(status, "Chưa thể xử lý yêu cầu. Hãy thử lại."),
                "request_id": request_id,
                "retryable": status in {429, 503, 504},
            }
        },
        status_code=status,
        headers={"Cache-Control": "no-store"},
    )


def may_review(db, context, proposal):
    from app.engine import may_review as rule

    return rule(db, context["workspace"], context["person"], proposal)


def is_demo(workspace):
    """Seeded sample workspace: both flags, so a real workspace never inherits demo powers."""
    return workspace.synthetic and workspace.kind == "demo"


LOOPBACK = {"127.0.0.1", "::1"}


def client_key(scope):
    """Per-visitor rate-limit key. The API binds loopback behind the web proxy, so every request
    arrives from 127.0.0.1; only then trust the proxy's X-FT-Client-IP (set from Caddy's XFF)."""
    host = (scope.get("client") or ("unknown",))[0]
    if host in LOOPBACK:
        for name, value in scope.get("headers") or []:
            if name == b"x-ft-client-ip":
                try:
                    return str(ipaddress.ip_address(value.decode("ascii").strip()))
                except (UnicodeDecodeError, ValueError):
                    break
    return host


SESSION_ISSUING_PATHS = {"/v1/sessions/demo", "/v1/workspaces/public", "/v1/join", "/v1/rejoin"}
PUBLIC_WORKSPACES_PER_IP_PER_DAY = 60


class Guard:
    def __init__(self, app):
        self.app = app
        self.requests = defaultdict(deque)
        self.daily = defaultdict(int)
        self.active = 0

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id

        started = False

        async def safe_send(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                protected = {b"cache-control", b"x-request-id", b"x-content-type-options"}
                message["headers"] = [
                    (k, v) for k, v in message["headers"] if k.lower() not in protected
                ] + [
                    (b"cache-control", b"no-store"),
                    (b"x-request-id", request_id.encode()),
                    (b"x-content-type-options", b"nosniff"),
                ]
            await send(message)

        key = client_key(scope)
        stamp = time.monotonic()
        if len(self.requests) > 2048:
            self.requests = defaultdict(
                deque, {k: v for k, v in self.requests.items() if v and stamp - v[-1] < 60}
            )
        history = self.requests[key]
        while history and stamp - history[0] >= 60:
            history.popleft()
        if scope["method"] == "POST" and scope["path"] in SESSION_ISSUING_PATHS:
            if len(history) >= settings.demo_sessions_per_minute:
                return await safe_error(429, "RATE_LIMIT", request_id)(scope, receive, safe_send)
            if scope["path"] == "/v1/workspaces/public":
                day = (key, datetime.now(UTC).date().isoformat())
                if len(self.daily) > 4096:
                    self.daily = defaultdict(
                        int, {k: v for k, v in self.daily.items() if k[1] == day[1]}
                    )
                if self.daily[day] >= PUBLIC_WORKSPACES_PER_IP_PER_DAY:
                    return await safe_error(429, "RATE_LIMIT", request_id)(
                        scope, receive, safe_send
                    )
                self.daily[day] += 1
            history.append(stamp)
        if self.active >= 32:
            return await safe_error(503, "BUSY", request_id)(scope, receive, safe_send)
        self.active += 1
        count = 0
        audio_upload = scope["path"] == "/v1/meetings/audio"
        body_limit = 16 * 1024 * 1024 if audio_upload else 128 * 1024

        async def bounded_receive():
            nonlocal count
            message = await receive()
            count += len(message.get("body", b""))
            if count > body_limit:
                raise HTTPException(413, "REQUEST_TOO_LARGE")
            return message

        try:
            async with asyncio.timeout(
                100 if audio_upload else 85 if scope["path"] == "/v1/assistant/ask" else 40
            ):
                await self.app(scope, bounded_receive, safe_send)
        except TimeoutError:
            if not started:
                await safe_error(504, "REQUEST_TIMEOUT", request_id)(scope, receive, safe_send)
        finally:
            self.active -= 1


app.add_middleware(Guard)

# Both surfaces use the same authenticated canonical domain and persistent queue.
app.include_router(audio_router)
app.include_router(assistant_router)
app.include_router(operator_router)
app.include_router(invites_router)
app.include_router(minutes_router)
app.include_router(exports_router)
app.include_router(discord_router)
app.include_router(calendar_router)
app.include_router(dependency_router)
app.include_router(project_graph_router)
app.include_router(team_brief_router)
app.include_router(events_stream_router)
app.include_router(analytics_router)
app.include_router(ocr_router)
app.include_router(slack_setup_router)
app.include_router(trello_setup_router)
app.include_router(telegram_setup_router)
app.include_router(make_slack_router(SlackBridge()))


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc):
    return safe_error(
        exc.status_code,
        exc.detail if isinstance(exc.detail, str) and exc.detail.isupper() else "REQUEST_ERROR",
        request.state.request_id,
    )


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc):
    return safe_error(422, "INVALID_INPUT", request.state.request_id)


@app.exception_handler(Exception)
async def internal_error(request: Request, exc):
    return safe_error(500, "INTERNAL_ERROR", getattr(request.state, "request_id", uuid4().hex))


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        database = True
    except Exception:
        database = False
    return {
        "database": database,
        "llm_configured": settings.llm_configured,
        "model_status": "LIVE_CONFIGURED" if settings.llm_configured else "UNAVAILABLE",
        "worker": "embedded_active" if settings.embed_workers else "separate_process_required",
    }


@app.post("/v1/sessions/demo", status_code=201)
def demo_session(db=Depends(get_db)):
    return create_demo(db)


@app.get("/v1/session")
def session(context=Depends(current), db=Depends(get_db)):
    return session_payload(db, context)


@app.post("/v1/session/logout", status_code=204)
def logout(context=Depends(current), db=Depends(get_db)):
    db.delete(context["session"])
    db.commit()
    return Response(status_code=204)


@app.post("/v1/session/switch-person")
def switch_person(body: SwitchPersonInput, context=Depends(current), db=Depends(get_db)):
    if not is_demo(context["workspace"]):
        raise HTTPException(403, "DEMO_SCOPE_REQUIRED")
    target = scoped(db, Person, body.person_id, context["workspace"].id)
    context["session"].person_id = target.id
    db.commit()
    return session_payload(db, {"workspace": context["workspace"], "person": target})


@app.post("/v1/session/colleague-token", status_code=201)
def colleague_token(body: SwitchPersonInput, context=Depends(current), db=Depends(get_db)):
    if context["workspace"].kind == "public_trial":
        raise HTTPException(403, "PERSONAL_CODE_REQUIRED")
    if not is_demo(context["workspace"]) and context["person"].role != "admin":
        raise HTTPException(403, "ADMIN_REQUIRED")
    target = scoped(db, Person, body.person_id, context["workspace"].id)
    raw_token = secrets.token_urlsafe(40)
    db.add(
        SessionToken(
            token_hash=token_hash(raw_token),
            workspace_id=context["workspace"].id,
            person_id=target.id,
            expires_at=now() + timedelta(hours=settings.session_ttl_hours),
        )
    )
    db.commit()
    return {
        "token": raw_token,
        "person": {"id": target.id, "display_name": target.display_name, "role": target.role},
    }


@app.get("/v1/projects")
def projects(context=Depends(current), db=Depends(get_db)):
    return {
        "items": [
            {"id": p.id, "name": p.name}
            for p in db.scalars(
                select(Project).where(Project.workspace_id == context["workspace"].id)
            )
        ]
    }


@app.post("/v1/projects", status_code=201)
def project_create(body: ProjectCreate, context=Depends(current), db=Depends(get_db)):
    if context["person"].role != "admin":
        raise HTTPException(403, "ADMIN_REQUIRED")
    existing = db.scalar(
        select(Project).where(
            Project.workspace_id == context["workspace"].id,
            Project.name == body.name,
        )
    )
    if existing:
        return {"id": existing.id, "name": existing.name}
    project = Project(workspace_id=context["workspace"].id, name=body.name)
    db.add(project)
    db.commit()
    return {"id": project.id, "name": project.name}


@app.get("/v1/people")
def people(context=Depends(current), db=Depends(get_db)):
    return {
        "items": [
            {"id": p.id, "display_name": p.display_name, "aliases": p.aliases, "role": p.role}
            for p in db.scalars(
                select(Person).where(Person.workspace_id == context["workspace"].id)
            )
        ]
    }


@app.post("/v1/people", status_code=201)
def person_create(body: PersonCreate, context=Depends(current), db=Depends(get_db)):
    if context["person"].role != "admin":
        raise HTTPException(403, "ADMIN_REQUIRED")
    raw_aliases = [
        body.display_name,
        body.display_name.lower(),
        *[a.strip() for a in body.aliases if a and a.strip()],
    ]
    dedup_aliases = list(dict.fromkeys(raw_aliases))[:15]
    rows = db.scalars(select(Person).where(Person.workspace_id == context["workspace"].id)).all()
    existing = next(
        (p for p in rows if p.display_name.casefold() == body.display_name.casefold()),
        None,
    )
    if existing:
        existing.aliases = list(dict.fromkeys([*(existing.aliases or []), *dedup_aliases]))[:15]
        db.commit()
        return {
            "id": existing.id,
            "display_name": existing.display_name,
            "aliases": existing.aliases,
            "role": existing.role,
        }
    person = Person(
        workspace_id=context["workspace"].id,
        display_name=body.display_name,
        aliases=dedup_aliases,
        role=body.role,
    )
    db.add(person)
    db.commit()
    return {
        "id": person.id,
        "display_name": person.display_name,
        "aliases": person.aliases,
        "role": person.role,
    }


@app.get("/v1/tasks")
def tasks(
    project_id: str | None = None,
    status: str | None = None,
    search: str | None = None,
    context=Depends(current),
    db=Depends(get_db),
):
    query = select(Task).where(Task.workspace_id == context["workspace"].id)
    if project_id:
        query = query.where(Task.project_id == project_id)
    if status:
        query = query.where(Task.status == status)
    if search:
        query = query.where(Task.title.ilike("%" + search[:100] + "%"))
    return {
        "items": tasks_json(
            db, db.scalars(query.order_by(Task.updated_at.desc()).limit(200)).all()
        )
    }


@app.post("/v1/tasks", status_code=201)
def task_create(body: TaskCreate, context=Depends(current), db=Depends(get_db)):
    patch = body.model_dump(mode="json", exclude={"project_id"})
    task = create_task(
        db, context["workspace"].id, body.project_id, patch, "manual:" + context["person"].id
    )
    db.commit()
    return task_json(db, task)


@app.get("/v1/tasks/{task_id}")
def task_get(task_id: str, context=Depends(current), db=Depends(get_db)):
    return task_detail(db, scoped(db, Task, task_id, context["workspace"].id))


@app.patch("/v1/tasks/{task_id}")
def task_patch(task_id: str, body: MutationInput, context=Depends(current), db=Depends(get_db)):
    task = mutate(
        db,
        context["workspace"].id,
        task_id,
        body.expected_version,
        body.patch.model_dump(mode="json", exclude_unset=True),
        "manual:" + context["person"].id,
        manual=True,
    )
    db.commit()
    return task_json(db, task)


@app.post("/v1/tasks/{task_id}/undo")
def task_undo(task_id: str, body: VersionInput, context=Depends(current), db=Depends(get_db)):
    task = undo(
        db,
        context["workspace"].id,
        task_id,
        body.expected_version,
        "manual:" + context["person"].id,
    )
    db.commit()
    return task_json(db, task)


@app.get("/v1/briefs/today")
def brief(context=Depends(current), db=Depends(get_db)):
    today = datetime.now(ZoneInfo(context["workspace"].timezone)).date().isoformat()
    rows = db.scalars(
        select(Task).where(
            Task.workspace_id == context["workspace"].id, Task.status.notin_(["done", "cancelled"])
        )
    ).all()
    pending = db.scalars(
        select(Proposal).where(
            Proposal.workspace_id == context["workspace"].id, Proposal.status == "pending"
        )
    ).all()
    serialized = tasks_json(db, rows)
    return {
        "due_today": [t for t in serialized if t["due_date"] == today],
        "overdue": [t for t in serialized if t["due_date"] and t["due_date"] < today],
        "waiting": [t for t in serialized if t["status"] == "blocked"],
        "needs_review": len(pending),
        "summary": f"Có {len(rows)} công việc đang mở và {len(pending)} đề xuất cần xem xét. Không dùng số liệu tiết kiệm thời gian giả định.",
    }


@app.get("/v1/integrations")
def integrations(context=Depends(current), db=Depends(get_db)):
    from app.audio import ASRConfig
    from app.db import IntegrationConnection

    rows = db.scalars(
        select(IntegrationConnection).where(
            IntegrationConnection.workspace_id == context["workspace"].id
        )
    ).all()
    asr_configured = False
    try:
        ASRConfig.from_environment().validate()
        asr_configured = True
    except HTTPException:
        asr_configured = False
    items = []
    for provider in ("slack", "discord", "telegram", "trello", "google_calendar", "asr"):
        if provider == "asr":
            items.append(
                {
                    "provider": "asr",
                    "status": "configured" if asr_configured else "setup_required",
                    "capabilities": ["transcribe"] if asr_configured else [],
                    "message": (
                        "Đã cấu hình dịch vụ phiên âm phía máy chủ; trạng thái thực tế chỉ được xác nhận khi xử lý âm thanh thành công."
                        if asr_configured
                        else "Chưa cấu hình dịch vụ phiên âm phía máy chủ; biên bản văn bản vẫn dùng được."
                    ),
                }
            )
            continue
        row = next((connection for connection in rows if connection.provider == provider), None)
        status = row.status if row else "setup_required"
        capabilities = []
        if status == "connected":
            capabilities = (
                ["read_events", "message_shortcut", "send_notification"]
                if provider == "slack"
                else ["read_events", "send_notification"]
                if provider in {"telegram", "discord"}
                else ["read_status"]
            )
            if provider in {"trello", "google_calendar"} and row.config.get("write_authorized"):
                capabilities.append("write_task")
        team_name = row.config.get("team_name") if row and isinstance(row.config, dict) else None
        items.append(
            {
                "provider": provider,
                "status": status,
                "capabilities": capabilities,
                "message": (
                    f"Đã đồng bộ trực tiếp với Slack Workspace {team_name} ({row.external_workspace_id}) qua Socket Mode."
                    if provider == "slack" and status == "connected" and team_name
                    else "Đã xác minh kết nối đọc; trạng thái ghi tùy kết quả từng tác vụ."
                    if status == "connected"
                    else "Chưa kết nối hoặc đã tạm dừng; không tự gửi nội dung ra ngoài."
                ),
            }
        )
    return {"items": items}


@app.post("/v1/ingest/text", status_code=202)
@app.post("/v1/ingest/transcript", status_code=202)
def ingest(body: IngestInput, context=Depends(current), db=Depends(get_db)):
    from sqlalchemy.exc import IntegrityError

    from app.ingestion import enqueue

    # Authority for automatic changes comes from the signed-in submitter, not the chosen speaker.
    submitter = {"submitted_by": context["person"].id}
    result = None
    try:
        result = enqueue(db, context["workspace"], body, metadata=submitter)
        db.commit()
    except IntegrityError:
        db.rollback()
        result = enqueue(db, context["workspace"], body, metadata=submitter)
        db.commit()
    return result


@app.get("/v1/jobs/{job_id}")
def job_get(job_id: str, context=Depends(current), db=Depends(get_db)):
    return job_json(scoped(db, Job, job_id, context["workspace"].id))


@app.get("/v1/sources")
def sources_list(
    project_id: str | None = None,
    context=Depends(current),
    db=Depends(get_db),
):
    query = select(SourceEvent).where(SourceEvent.workspace_id == context["workspace"].id)
    if project_id:
        scoped(db, Project, project_id, context["workspace"].id)
        query = query.where(SourceEvent.project_id == project_id)
    rows = db.scalars(
        query.order_by(SourceEvent.occurred_at.asc(), SourceEvent.received_at.asc()).limit(100)
    ).all()
    visible = [row for row in rows if not row.data.get("removed")]
    return {"items": source_events_json(db, visible)}


@app.post("/v1/jobs/{job_id}/retry")
def job_retry(job_id: str, context=Depends(current), db=Depends(get_db)):
    from app.db import now

    job = scoped(db, Job, job_id, context["workspace"].id, lock=True)
    if job.state not in {"failed", "retry"} or job.attempts >= settings.job_max_attempts:
        raise HTTPException(409, "RETRY_LIMIT")
    job.state, job.next_run, job.error = "pending", now(), None
    db.commit()
    return job_json(job)


@app.get("/v1/proposals")
def proposals(context=Depends(current), db=Depends(get_db)):
    rows = db.scalars(
        select(Proposal)
        .where(Proposal.workspace_id == context["workspace"].id)
        .order_by(Proposal.created_at.desc())
        .limit(200)
    )
    return {"items": [proposal_json(db, proposal) for proposal in rows]}


@app.post("/v1/proposals/{proposal_id}/accept")
def proposal_accept(
    proposal_id: str, body: AcceptInput, context=Depends(current), db=Depends(get_db)
):
    from app.db import Workspace
    from app.engine import accept_proposal

    db.scalar(select(Workspace).where(Workspace.id == context["workspace"].id).with_for_update())
    proposal = scoped(db, Proposal, proposal_id, context["workspace"].id, lock=True)
    if not may_review(db, context, proposal):
        raise HTTPException(403, "REVIEW_AUTHORITY_REQUIRED")
    task = accept_proposal(
        db,
        proposal,
        context["person"].id,
        body.patch.model_dump(mode="json", exclude_unset=True) if body.patch else None,
    )
    db.commit()
    return {"proposal": proposal_json(db, proposal), "task": task_json(db, task) if task else None}


@app.post("/v1/proposals/{proposal_id}/reject")
def proposal_reject(proposal_id: str, context=Depends(current), db=Depends(get_db)):
    from app.db import Workspace

    db.scalar(select(Workspace).where(Workspace.id == context["workspace"].id).with_for_update())
    proposal = scoped(db, Proposal, proposal_id, context["workspace"].id, lock=True)
    if not may_review(db, context, proposal):
        raise HTTPException(403, "REVIEW_AUTHORITY_REQUIRED")
    if proposal.status != "pending":
        raise HTTPException(409, "PROPOSAL_ALREADY_REVIEWED")
    proposal.status = "rejected"
    db.commit()
    return proposal_json(db, proposal)


@app.get("/v1/decisions")
def decisions(context=Depends(current), db=Depends(get_db)):
    rows = db.scalars(
        select(Decision).where(Decision.workspace_id == context["workspace"].id).limit(200)
    )
    from app.db import Evidence

    return {
        "items": [
            {
                "id": row.id,
                "statement": row.statement,
                "created_at": row.created_at,
                "evidence": [
                    evidence_json(db, e)
                    for e in db.scalars(
                        select(Evidence).where(
                            Evidence.workspace_id == context["workspace"].id,
                            Evidence.id.in_(row.evidence_ids),
                        )
                    )
                ],
            }
            for row in rows
        ]
    }


@app.get("/v1/demo/scenarios")
def demo_scenarios(context=Depends(current)):
    from app.fixtures import scenarios

    if not is_demo(context["workspace"]):
        raise HTTPException(403, "DEMO_SCOPE_REQUIRED")

    return {
        "items": [
            {
                **scenario,
                "steps": [
                    {key: value for key, value in step.items() if key != "fixture"}
                    for step in scenario["steps"]
                ],
            }
            for scenario in scenarios()
        ]
    }


@app.post("/v1/workspaces/{workspace_id}/demo/reset")
def demo_reset(workspace_id: str, context=Depends(current), db=Depends(get_db)):
    from sqlalchemy import delete

    from app.auth import seed
    from app.db import (
        Dependency,
        Evidence,
        ExternalMapping,
        Outbox,
        SourceEvent,
        TaskEvent,
        TaskEvidence,
    )

    if workspace_id != context["workspace"].id or not is_demo(context["workspace"]):
        raise HTTPException(403, "DEMO_SCOPE_REQUIRED")
    workspace = context["workspace"]
    from app.db import Workspace

    db.scalar(select(Workspace).where(Workspace.id == workspace.id).with_for_update())
    ids = list(db.scalars(select(Task.id).where(Task.workspace_id == workspace.id)))
    db.execute(delete(TaskEvidence).where(TaskEvidence.task_id.in_(ids)))
    for model in (
        ExternalMapping,
        Outbox,
        Dependency,
        TaskEvent,
        Proposal,
        Decision,
        Job,
        Evidence,
        SourceEvent,
        Task,
    ):
        db.execute(delete(model).where(model.workspace_id == workspace.id))
    project = db.scalar(select(Project).where(Project.workspace_id == workspace.id).limit(1))
    people = list(
        db.scalars(
            select(Person).where(Person.workspace_id == workspace.id).order_by(Person.display_name)
        )
    )
    seed(db, workspace, project, people)
    db.commit()
    return {"reset": True, "synthetic": True}


@app.post("/v1/tasks/{task_id}/complete")
@app.post("/v1/tasks/{task_id}/cancel")
def task_lifecycle(
    task_id: str, body: VersionInput, request: Request, context=Depends(current), db=Depends(get_db)
):
    operation = "COMPLETE" if request.url.path.endswith("/complete") else "CANCEL"
    task = mutate(
        db,
        context["workspace"].id,
        task_id,
        body.expected_version,
        {"status": "done" if operation == "COMPLETE" else "cancelled"},
        "manual:" + context["person"].id,
        operation=operation,
        manual=True,
    )
    db.commit()
    return task_json(db, task)


@app.get("/v1/tasks/{task_id}/evidence")
@app.get("/v1/tasks/{task_id}/timeline")
@app.get("/v1/tasks/{task_id}/dependencies")
def task_sections(task_id: str, request: Request, context=Depends(current), db=Depends(get_db)):
    detail = task_detail(db, scoped(db, Task, task_id, context["workspace"].id))
    key = {"evidence": "evidence", "timeline": "history", "dependencies": "dependencies"}[
        request.url.path.rsplit("/", 1)[-1]
    ]
    return {"items": detail[key]}


def _ics_escape(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


@app.get("/v1/calendar/ics")
@app.get("/v1/calendar.ics")
def calendar_ics(
    project_id: str | None = None,
    person_id: str | None = None,
    context=Depends(current),
    db=Depends(get_db),
):
    query = select(Task).where(
        Task.workspace_id == context["workspace"].id,
        Task.status.notin_(["cancelled"]),
        Task.due_date.is_not(None),
    )
    if project_id:
        scoped(db, Project, project_id, context["workspace"].id)
        query = query.where(Task.project_id == project_id)
    if person_id:
        scoped(db, Person, person_id, context["workspace"].id)
        query = query.where(Task.owner_id == person_id)
    rows = db.scalars(query.order_by(Task.due_date.asc(), Task.updated_at.desc()).limit(200)).all()
    stamp = now().strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//FOLLOWTHROUGH//Canonical Commitment Ledger//VI",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_ics_escape(context['workspace'].name)}",
    ]
    for task in rows:
        try:
            start_day = date.fromisoformat(task.due_date)
        except (TypeError, ValueError):
            continue
        end_day = start_day + timedelta(days=1)
        owner = db.get(Person, task.owner_id) if task.owner_id else None
        ev_id = db.scalar(
            select(TaskEvidence.evidence_id).where(TaskEvidence.task_id == task.id).limit(1)
        )
        quote = ""
        if ev_id:
            ev = db.get(Evidence, ev_id)
            if ev and not ev.unavailable:
                quote = ev.quote
        desc_parts = [
            f"ID: {task.id}",
            f"Phiên bản: v{task.version}",
            f"Trạng thái: {task.status}",
            f"Phụ trách: {owner.display_name if owner else 'Chưa giao'}",
        ]
        if quote:
            desc_parts.append(f"Bằng chứng: {quote}")
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{task.id}@followthrough.local",
                f"DTSTAMP:{stamp}",
                f"SEQUENCE:{task.version}",
                f"DTSTART;VALUE=DATE:{start_day.strftime('%Y%m%d')}",
                f"DTEND;VALUE=DATE:{end_day.strftime('%Y%m%d')}",
                f"SUMMARY:{_ics_escape(task.title)}",
                f"DESCRIPTION:{_ics_escape(' | '.join(desc_parts))}",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    folded = []
    for line in lines:
        part = ""
        for char in line:
            if len((part + char).encode("utf-8")) > 75:
                folded.append(part)
                part = " "
            part += char
        folded.append(part)
    ics_payload = "\r\n".join(folded) + "\r\n"
    return Response(
        content=ics_payload,
        media_type="text/calendar; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="followthrough.ics"',
            "Cache-Control": "no-store",
        },
    )


@app.patch("/v1/settings")
def settings_update(body: SettingsInput, context=Depends(current), db=Depends(get_db)):
    if context["person"].role != "admin":
        raise HTTPException(403, "ADMIN_REQUIRED")
    context["workspace"].automation_policy = body.automation_policy
    db.commit()
    return workspace_json(context["workspace"])
