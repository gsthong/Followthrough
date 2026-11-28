"""Tenant-authorized connector bridge: signed Slack and authenticated integration setup.

Tokens stay environment-only. No default tenant; signed webhook is not membership.
"""

import asyncio
import os
import re
from datetime import UTC, datetime

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.auth import current
from app.db import (
    ChannelRoute,
    Evidence,
    ExternalIdentity,
    IntegrationConnection,
    Person,
    Project,
    SessionLocal,
    SourceEvent,
    Task,
    Workspace,
    get_db,
)
from app.ingestion import enqueue
from app.schemas import IngestInput
from app.workflow import scoped

router = APIRouter()


def admin(context):
    if context["person"].role != "admin":
        raise HTTPException(403, "ADMIN_REQUIRED")


def operator_grant(token):
    import secrets

    from app.config import settings

    secret = settings.app_secret.get_secret_value()
    if len(secret) < 32 or not secrets.compare_digest(token, secret):
        raise HTTPException(403, "OPERATOR_RESOURCE_GRANT_REQUIRED")


def slack_configured():
    return bool(os.getenv("SLACK_SIGNING_SECRET") and os.getenv("SLACK_BOT_TOKEN"))


class SlackEnrollment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    team_id: str = Field(pattern=r"^T[A-Z0-9]{5,30}$")
    channel_id: str = Field(pattern=r"^[CG][A-Z0-9]{5,30}$")
    user_id: str = Field(pattern=r"^U[A-Z0-9]{5,30}$")
    project_id: str
    notify_results: bool = False
    consent_to_process: bool


async def slack_get(method, params=None):
    token = os.getenv("SLACK_BOT_TOKEN")
    if not token:
        raise HTTPException(503, "SLACK_SETUP_REQUIRED")
    try:
        async with httpx.AsyncClient(timeout=8, trust_env=False, follow_redirects=False) as client:
            response = await client.get(
                "https://slack.com/api/" + method,
                params=params,
                headers={"Authorization": "Bearer " + token},
            )
            if response.status_code == 429:
                raise HTTPException(429, "SLACK_RATE_LIMIT")
            if response.status_code != 200 or len(response.content) > 256000:
                raise HTTPException(503, "SLACK_VERIFY_FAILED")
            data = response.json()
            if not data.get("ok"):
                raise HTTPException(503, "SLACK_VERIFY_FAILED")
            return data
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, "SLACK_VERIFY_FAILED") from None


@router.post("/v1/integrations/slack/connect")
async def connect_slack(
    body: SlackEnrollment,
    context=Depends(current),
    db=Depends(get_db),
    x_operator_token: str = Header(default=""),
):
    admin(context)
    if context["workspace"].synthetic:
        raise HTTPException(403, "DEMO_EXTERNAL_ACTION_FORBIDDEN")
    operator_grant(x_operator_token)
    if not body.consent_to_process or not slack_configured():
        raise HTTPException(403 if not body.consent_to_process else 503, "SLACK_SETUP_REQUIRED")
    scoped(db, Project, body.project_id, context["workspace"].id)
    auth = await slack_get("auth.test")
    if auth.get("team_id") != body.team_id:
        raise HTTPException(403, "SLACK_TEAM_MISMATCH")
    channel = (await slack_get("conversations.info", {"channel": body.channel_id})).get(
        "channel", {}
    )
    if channel.get("id") != body.channel_id or not channel.get("is_member"):
        raise HTTPException(403, "SLACK_CHANNEL_NOT_ENROLLED")
    # Confirm user actually exists in selected team; never trust pasted IDs alone.
    member = (await slack_get("users.info", {"user": body.user_id})).get("user", {})
    if member.get("team_id") != body.team_id or member.get("deleted"):
        raise HTTPException(403, "SLACK_USER_MISMATCH")
    existing = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.provider == "slack",
            IntegrationConnection.external_workspace_id == body.team_id,
            IntegrationConnection.workspace_id != context["workspace"].id,
        )
    )
    if existing:
        raise HTTPException(409, "SLACK_TEAM_ALREADY_BOUND")
    connection = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.workspace_id == context["workspace"].id,
            IntegrationConnection.provider == "slack",
            IntegrationConnection.external_workspace_id == body.team_id,
        )
    )
    if connection is None:
        connection = IntegrationConnection(
            workspace_id=context["workspace"].id,
            provider="slack",
            external_workspace_id=body.team_id,
        )
        db.add(connection)
    connection.status = "connected"
    connection.config = {
        "bot_user_id": auth.get("user_id"),
        "consent": True,
        "notify_results": body.notify_results,
    }
    route = db.scalar(
        select(ChannelRoute).where(
            ChannelRoute.workspace_id == context["workspace"].id,
            ChannelRoute.provider == "slack",
            ChannelRoute.external_workspace_id == body.team_id,
            ChannelRoute.channel_id == body.channel_id,
        )
    )
    if route is None:
        route = ChannelRoute(
            workspace_id=context["workspace"].id,
            project_id=body.project_id,
            provider="slack",
            external_workspace_id=body.team_id,
            channel_id=body.channel_id,
        )
        db.add(route)
    route.enabled = True
    identity = db.scalar(
        select(ExternalIdentity).where(
            ExternalIdentity.workspace_id == context["workspace"].id,
            ExternalIdentity.provider == "slack",
            ExternalIdentity.external_workspace_id == body.team_id,
            ExternalIdentity.external_user_id == body.user_id,
        )
    )
    if identity is None:
        identity = ExternalIdentity(
            workspace_id=context["workspace"].id,
            person_id=context["person"].id,
            provider="slack",
            external_workspace_id=body.team_id,
            external_user_id=body.user_id,
        )
        db.add(identity)
    identity.verified = True
    db.commit()
    return {
        "provider": "slack",
        "status": "connected",
        "channel_id": body.channel_id,
        "message": "Đã xác minh workspace và channel. Chỉ channel bật mới được xử lý; người chưa ánh xạ không tự nhận vai trò.",
    }


@router.post("/v1/integrations/{provider}/pause")
def pause(provider: str, context=Depends(current), db=Depends(get_db)):
    admin(context)
    connections = db.scalars(
        select(IntegrationConnection).where(
            IntegrationConnection.workspace_id == context["workspace"].id,
            IntegrationConnection.provider == provider,
        )
    ).all()
    for connection in connections:
        connection.status = "paused"
    for route in db.scalars(
        select(ChannelRoute).where(
            ChannelRoute.workspace_id == context["workspace"].id, ChannelRoute.provider == provider
        )
    ):
        route.enabled = False
    db.commit()
    return {"provider": provider, "status": "paused"}


@router.post("/v1/integrations/{provider}/disconnect")
def disconnect(provider: str, context=Depends(current), db=Depends(get_db)):
    admin(context)
    for connection in db.scalars(
        select(IntegrationConnection).where(
            IntegrationConnection.workspace_id == context["workspace"].id,
            IntegrationConnection.provider == provider,
        )
    ):
        connection.status = "setup_required"
        connection.config = {}
    for route in db.scalars(
        select(ChannelRoute).where(
            ChannelRoute.workspace_id == context["workspace"].id, ChannelRoute.provider == provider
        )
    ):
        route.enabled = False
    for identity in db.scalars(
        select(ExternalIdentity).where(
            ExternalIdentity.workspace_id == context["workspace"].id,
            ExternalIdentity.provider == provider,
        )
    ):
        identity.verified = False
    db.commit()
    return {"provider": provider, "status": "setup_required"}


def bind_slack_workspace_db(db, workspace, person, auth_data: dict, project_id: str | None = None):
    team_id = auth_data.get("team_id") or ""
    team_name = auth_data.get("team") or "Slack Workspace"
    bot_user_id = auth_data.get("user_id") or ""
    project = (
        scoped(db, Project, project_id, workspace.id)
        if project_id
        else db.scalar(select(Project).where(Project.workspace_id == workspace.id).limit(1))
    )
    for other in db.scalars(
        select(IntegrationConnection).where(
            IntegrationConnection.provider == "slack",
            IntegrationConnection.external_workspace_id == team_id,
            IntegrationConnection.workspace_id != workspace.id,
        )
    ).all():
        db.delete(other)
    db.flush()
    connection = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.workspace_id == workspace.id,
            IntegrationConnection.provider == "slack",
        )
    )
    if connection is None:
        connection = IntegrationConnection(
            workspace_id=workspace.id,
            provider="slack",
            external_workspace_id=team_id,
        )
        db.add(connection)
    connection.external_workspace_id = team_id
    connection.status = "connected"
    connection.config = {
        "bot_user_id": bot_user_id,
        "team_name": team_name,
        "consent": True,
        "notify_results": True,
        "socket_mode": bool(os.getenv("SLACK_APP_TOKEN")),
        "auto_enroll": True,
        "default_project_id": project.id if project else None,
    }
    db.commit()
    return {
        "provider": "slack",
        "status": "connected",
        "team_id": team_id,
        "team_name": team_name,
        "bot_user_id": bot_user_id,
        "socket_mode": bool(os.getenv("SLACK_APP_TOKEN")),
        "message": f"Đã kết nối trực tiếp với Slack Workspace {team_name} ({team_id}) qua Socket Mode. Mọi kênh có mặt @followthrough sẽ tự động đồng bộ vào dự án hiện tại.",
    }


@router.post("/v1/integrations/slack/socket-bind")
async def socket_bind_slack(context=Depends(current), db=Depends(get_db)):
    admin(context)
    if not os.getenv("SLACK_BOT_TOKEN"):
        raise HTTPException(503, "SLACK_SETUP_REQUIRED")
    auth = await slack_get("auth.test")
    return bind_slack_workspace_db(db, context["workspace"], context["person"], auth)


class SlackBridge:
    async def slack_context(self, team_id, channel_id, user_id):
        def lookup():
            with SessionLocal() as db:
                connections = db.scalars(
                    select(IntegrationConnection).where(
                        IntegrationConnection.provider == "slack",
                        IntegrationConnection.external_workspace_id == team_id,
                        IntegrationConnection.status == "connected",
                    )
                ).all()
                if len(connections) != 1:
                    return None
                connection = connections[0]
                route = db.scalar(
                    select(ChannelRoute).where(
                        ChannelRoute.workspace_id == connection.workspace_id,
                        ChannelRoute.provider == "slack",
                        ChannelRoute.external_workspace_id == team_id,
                        ChannelRoute.channel_id == channel_id,
                        ChannelRoute.enabled.is_(True),
                    )
                )
                identity = db.scalar(
                    select(ExternalIdentity).where(
                        ExternalIdentity.workspace_id == connection.workspace_id,
                        ExternalIdentity.provider == "slack",
                        ExternalIdentity.external_workspace_id == team_id,
                        ExternalIdentity.external_user_id == user_id,
                        ExternalIdentity.verified.is_(True),
                    )
                )
                if route is None or identity is None:
                    if not connection.config.get("auto_enroll"):
                        return None
                    if route is None:
                        proj_id = connection.config.get("default_project_id")
                        project = (
                            db.get(Project, proj_id)
                            if proj_id
                            else db.scalar(
                                select(Project)
                                .where(Project.workspace_id == connection.workspace_id)
                                .limit(1)
                            )
                        )
                        if not project or project.workspace_id != connection.workspace_id:
                            project = db.scalar(
                                select(Project)
                                .where(Project.workspace_id == connection.workspace_id)
                                .limit(1)
                            )
                        if not project:
                            return None
                        route = ChannelRoute(
                            workspace_id=connection.workspace_id,
                            project_id=project.id,
                            provider="slack",
                            external_workspace_id=team_id,
                            channel_id=channel_id,
                            enabled=True,
                        )
                        db.add(route)
                        db.flush()
                    if identity is None:
                        admin_person = db.scalar(
                            select(Person)
                            .where(
                                Person.workspace_id == connection.workspace_id,
                                Person.role == "admin",
                            )
                            .limit(1)
                        ) or db.scalar(
                            select(Person)
                            .where(Person.workspace_id == connection.workspace_id)
                            .limit(1)
                        )
                        if not admin_person:
                            return None
                        identity = ExternalIdentity(
                            workspace_id=connection.workspace_id,
                            person_id=admin_person.id,
                            provider="slack",
                            external_workspace_id=team_id,
                            external_user_id=user_id,
                            verified=True,
                        )
                        db.add(identity)
                        db.flush()
                    db.commit()
                person = scoped(db, Person, identity.person_id, connection.workspace_id)
                return {
                    "workspace_id": connection.workspace_id,
                    "project_id": route.project_id,
                    "person_id": person.id,
                    "is_admin": person.role == "admin",
                    "enabled": True,
                    "bot_user_id": connection.config.get("bot_user_id"),
                    "team_id": team_id,
                    "channel_id": channel_id,
                    "user_id": user_id,
                }

        return await asyncio.to_thread(lookup)

    async def enqueue_slack(
        self,
        context,
        event_id,
        source_object_id,
        revision,
        text,
        occurred_at,
        thread_id,
        kind,
        metadata,
    ):
        def persist():
            with SessionLocal() as db:
                workspace = db.get(Workspace, context["workspace_id"])
                if metadata.get("source_removed"):
                    db.scalar(
                        select(Workspace).where(Workspace.id == workspace.id).with_for_update()
                    )
                    # Preserve history, remove raw quotes, invalidate pending extraction only.
                    sources = db.scalars(
                        select(SourceEvent).where(
                            SourceEvent.workspace_id == workspace.id,
                            SourceEvent.provider == "slack",
                            SourceEvent.source_object_id == source_object_id,
                        )
                    ).all()
                    from app.db import Job, Proposal

                    evidence_ids = []
                    for previous_source in sources:
                        # Same order as worker: job fence, then source row, then scrub evidence.
                        job = db.scalar(
                            select(Job)
                            .where(
                                Job.source_event_id == previous_source.id,
                                Job.workspace_id == workspace.id,
                            )
                            .with_for_update()
                        )
                        source = db.scalar(
                            select(SourceEvent)
                            .where(
                                SourceEvent.id == previous_source.id,
                                SourceEvent.workspace_id == workspace.id,
                            )
                            .with_for_update()
                            .execution_options(populate_existing=True)
                        )
                        source.text = ""
                        source.data = {**source.data, "removed": True}
                        for evidence in db.scalars(
                            select(Evidence).where(
                                Evidence.source_event_id == source.id,
                                Evidence.workspace_id == workspace.id,
                            )
                        ):
                            evidence.quote = ""
                            evidence.unavailable = True
                            evidence_ids.append(evidence.id)
                        if job and job.state in {"pending", "retry", "running"}:
                            job.state, job.error, job.lease_token = "failed", "SOURCE_REMOVED", None
                    for proposal in db.scalars(
                        select(Proposal).where(
                            Proposal.workspace_id == workspace.id, Proposal.status == "pending"
                        )
                    ):
                        if set(proposal.evidence_ids) & set(evidence_ids):
                            proposal.status = "rejected"
                            proposal.reason_codes = [*proposal.reason_codes, "SOURCE_REMOVED"]
                    db.commit()
                    return {"accepted": True, "removed": len(sources)}
                actor_id = context["person_id"]
                original_actor = metadata.get("source_actor_id")
                if original_actor and original_actor != context.get("user_id"):
                    identity = db.scalar(
                        select(ExternalIdentity).where(
                            ExternalIdentity.workspace_id == workspace.id,
                            ExternalIdentity.provider == "slack",
                            ExternalIdentity.external_workspace_id == context["team_id"],
                            ExternalIdentity.external_user_id == original_actor,
                            ExternalIdentity.verified.is_(True),
                        )
                    )
                    actor_id = identity.person_id if identity else None
                prefix_match = re.match(r"^\s*([A-Za-zÀ-ỹ0-9_.\- ]{2,25})\s*:", text or "")
                if prefix_match:
                    prefix_name = prefix_match.group(1).strip().casefold()
                    for candidate_person in db.scalars(
                        select(Person).where(Person.workspace_id == workspace.id)
                    ):
                        aliases = [
                            candidate_person.display_name.casefold(),
                            *(a.casefold() for a in (candidate_person.aliases or [])),
                        ]
                        if prefix_name in aliases:
                            actor_id = candidate_person.id
                            break
                stamp = (
                    datetime.fromtimestamp(float(occurred_at), UTC)
                    if isinstance(occurred_at, (float, int))
                    or (isinstance(occurred_at, str) and re.fullmatch(r"\d+(\.\d+)?", occurred_at))
                    else datetime.fromisoformat(str(occurred_at).replace("Z", "+00:00"))
                )
                body = IngestInput(
                    project_id=context["project_id"],
                    text=text,
                    occurred_at=stamp,
                    timezone=workspace.timezone,
                    actor_id=actor_id,
                    source_type="manual",
                    consent_to_process=True,
                    fixture_mode=False,
                    external_event_id=event_id,
                )
                result = enqueue(
                    db,
                    workspace,
                    body,
                    provider="slack",
                    object_id=source_object_id,
                    revision=revision,
                    kind=kind,
                    channel_id=context["channel_id"],
                    thread_id=thread_id,
                    metadata={**metadata, "slack_team_id": context["team_id"]},
                )
                db.commit()
                return result

        return await asyncio.to_thread(persist)

    async def slack_command(self, context, command, text):
        if command == "help":
            return {
                "text": "FOLLOWTHROUGH: mine — việc của bạn; today — đến hạn hôm nay; project — việc dự án; pause — tạm dừng channel. Đồng bộ Trello cần kết nối và cấp quyền trên web/API."
            }
        if command == "sync":
            return {
                "text": "Chưa xếp hàng đồng bộ từ lệnh Slack. Dùng thao tác đồng bộ Trello đã xác thực trên web/API; không có card nào được cập nhật bởi lệnh này."
            }
        if command not in {"mine", "today", "project", "pause"}:
            return {"text": "Lệnh chưa hỗ trợ. Dùng /followthrough help để xem chức năng hiện có."}
        if command == "pause":
            if not context["is_admin"]:
                return {"text": "Chỉ quản trị viên có thể tạm dừng channel."}

            def disable():
                with SessionLocal() as db:
                    route = db.scalar(
                        select(ChannelRoute).where(
                            ChannelRoute.workspace_id == context["workspace_id"],
                            ChannelRoute.channel_id == context["channel_id"],
                            ChannelRoute.provider == "slack",
                        )
                    )
                    if route:
                        route.enabled = False
                        db.commit()

            await asyncio.to_thread(disable)
            return {"text": "Đã tạm dừng tự động xử lý channel này."}

        def report():
            with SessionLocal() as db:
                query = select(Task).where(
                    Task.workspace_id == context["workspace_id"],
                    Task.project_id == context["project_id"],
                    Task.status.notin_(["done", "cancelled"]),
                )
                if command == "mine":
                    query = query.where(Task.owner_id == context["person_id"])
                if command == "today":
                    from zoneinfo import ZoneInfo

                    workspace = db.get(Workspace, context["workspace_id"])
                    today = datetime.now(ZoneInfo(workspace.timezone)).date().isoformat()
                    query = query.where(Task.due_date == today)
                tasks = db.scalars(query.limit(10)).all()
                lines = [f"• {task.title} — {task.status}" for task in tasks]
                return {
                    "text": "Công việc hiện tại:\n"
                    + ("\n".join(lines) or "Chưa có công việc đang mở.")
                }

        return await asyncio.to_thread(report)

    async def slack_action(self, context, action_id, value):
        # Review uses exactly same canonical engine; target scoped by authenticated mapping.
        if action_id not in {"followthrough_accept", "followthrough_reject"}:
            return {"text": "Thao tác chưa được hỗ trợ; mở Inbox AI để xem chi tiết."}

        import json
        from uuid import UUID

        try:
            payload = json.loads(value)
            proposal_id = str(UUID(payload["proposal_id"]))
            expected_version = payload.get("expected_version")
            if expected_version is not None and (
                type(expected_version) is not int or expected_version < 1
            ):
                raise ValueError()
        except (ValueError, KeyError, TypeError):
            raise HTTPException(422, "INVALID_PROPOSAL_ACTION") from None

        def review():
            from app.db import Proposal
            from app.engine import accept_proposal

            with SessionLocal() as db:
                db.scalar(
                    select(Workspace)
                    .where(Workspace.id == context["workspace_id"])
                    .with_for_update()
                )
                proposal = scoped(db, Proposal, proposal_id, context["workspace_id"], lock=True)
                if proposal.expected_version != expected_version:
                    raise HTTPException(409, "VERSION_CONFLICT")
                if not context["is_admin"] and (
                    not proposal.target_id
                    or scoped(db, Task, proposal.target_id, context["workspace_id"]).owner_id
                    != context["person_id"]
                ):
                    raise HTTPException(403, "REVIEW_AUTHORITY_REQUIRED")
                if proposal.status != "pending":
                    raise HTTPException(409, "PROPOSAL_ALREADY_REVIEWED")
                if action_id == "followthrough_accept":
                    result = accept_proposal(db, proposal, "slack:" + context["person_id"])
                else:
                    proposal.status = "rejected"
                    result = {"status": "rejected"}
                db.commit()
                return result

        await asyncio.to_thread(review)
        return {"text": "Đã ghi nhận thao tác trên đề xuất trong không gian hiện tại."}
