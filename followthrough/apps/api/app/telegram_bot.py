"""Official Telegram bot transport using the existing canonical database and engine.

Long polling needs no public webhook. Only operator-enrolled chats/users are read.
No unofficial user-account session, Zalo scraping, or separate task database.
"""

import asyncio
import os
from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import exists, select

from app.auth import current
from app.db import (
    ChannelRoute,
    ExternalIdentity,
    IntegrationConnection,
    Job,
    Person,
    Project,
    Proposal,
    SessionLocal,
    SourceEvent,
    Task,
    Workspace,
    get_db,
)
from app.delivery import claim, expire_stale_claims, undelivered
from app.ingestion import enqueue
from app.integration_bridge import admin, operator_grant
from app.schemas import IngestInput
from app.workflow import scoped, undo

router = APIRouter()


def telegram_client():
    from followthrough_connectors.telegram import TelegramClient

    return TelegramClient()


class Enrollment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chat_id: int
    user_id: int = Field(gt=0)
    project_id: str
    consent_to_process: bool
    voice_consent: bool = False


@router.post("/v1/integrations/telegram/connect")
async def connect(
    body: Enrollment,
    context=Depends(current),
    db=Depends(get_db),
    x_operator_token: str = Header(default=""),
):
    admin(context)
    if context["workspace"].synthetic:
        raise HTTPException(403, "DEMO_EXTERNAL_ACTION_FORBIDDEN")
    operator_grant(x_operator_token)
    if not body.consent_to_process:
        raise HTTPException(403, "CONSENT_REQUIRED")
    scoped(db, Project, body.project_id, context["workspace"].id)
    client = telegram_client()
    try:
        identity = await client.get_me()
    except Exception:
        raise HTTPException(503, "TELEGRAM_SETUP_REQUIRED") from None
    finally:
        await client.aclose()
    external = str(body.chat_id)
    connection = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.provider == "telegram",
            IntegrationConnection.external_workspace_id == external,
        )
    )
    if connection and connection.workspace_id != context["workspace"].id:
        raise HTTPException(409, "TELEGRAM_CHAT_ALREADY_BOUND")
    if connection is None:
        connection = IntegrationConnection(
            workspace_id=context["workspace"].id,
            provider="telegram",
            external_workspace_id=external,
        )
        db.add(connection)
    connection.status = "connected"
    connection.config = {
        "bot_id": identity["id"],
        "project_id": body.project_id,
        "user_id": str(body.user_id),
        "consent": True,
        "voice_consent": body.voice_consent,
    }
    route = db.scalar(
        select(ChannelRoute).where(
            ChannelRoute.workspace_id == context["workspace"].id,
            ChannelRoute.provider == "telegram",
            ChannelRoute.channel_id == external,
        )
    )
    if route is None:
        route = ChannelRoute(
            workspace_id=context["workspace"].id,
            project_id=body.project_id,
            provider="telegram",
            external_workspace_id=external,
            channel_id=external,
        )
        db.add(route)
    route.enabled = True
    user = db.scalar(
        select(ExternalIdentity).where(
            ExternalIdentity.workspace_id == context["workspace"].id,
            ExternalIdentity.provider == "telegram",
            ExternalIdentity.external_workspace_id == external,
            ExternalIdentity.external_user_id == str(body.user_id),
        )
    )
    if user is None:
        user = ExternalIdentity(
            workspace_id=context["workspace"].id,
            person_id=context["person"].id,
            provider="telegram",
            external_workspace_id=external,
            external_user_id=str(body.user_id),
        )
        db.add(user)
    user.verified = True
    db.commit()
    return {
        "provider": "telegram",
        "status": "connected",
        "bot_verified": True,
        "chat_binding": "operator_authorized",
        "message": "Đã xác minh bot; chỉ chat/user được chủ vận hành cấp quyền mới xử lý. Chưa coi là đã nhận tin nhắn thật.",
    }


def mapped_context(db, event):
    external = str(event["chat_id"])
    connection = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.provider == "telegram",
            IntegrationConnection.external_workspace_id == external,
            IntegrationConnection.status == "connected",
        )
    )
    if connection is None:
        return None
    route = db.scalar(
        select(ChannelRoute).where(
            ChannelRoute.workspace_id == connection.workspace_id,
            ChannelRoute.provider == "telegram",
            ChannelRoute.channel_id == external,
            ChannelRoute.enabled.is_(True),
        )
    )
    identity = db.scalar(
        select(ExternalIdentity).where(
            ExternalIdentity.workspace_id == connection.workspace_id,
            ExternalIdentity.provider == "telegram",
            ExternalIdentity.external_workspace_id == external,
            ExternalIdentity.external_user_id == str(event["user_id"]),
            ExternalIdentity.verified.is_(True),
        )
    )
    if route is None or identity is None:
        return None
    person = scoped(db, Person, identity.person_id, connection.workspace_id)
    return {
        "connection": connection,
        "workspace": db.get(Workspace, connection.workspace_id),
        "person": person,
        "project_id": route.project_id,
        "route": route,
    }


async def process_update(update, client, factory=SessionLocal):
    from followthrough_connectors.telegram import parse_update

    event = parse_update(update)
    if not event:
        return {"ignored": True}
    with factory() as db:
        context = mapped_context(db, event)
        if context is None:
            return {"ignored": True, "reason": "CHAT_OR_USER_NOT_ENROLLED"}
        workspace = context["workspace"]
        db.scalar(select(Workspace).where(Workspace.id == workspace.id).with_for_update())
        connection = context["connection"]
        last_update = int(connection.config.get("last_update_id", -1))
        if event["update_id"] <= last_update:
            return {"ignored": True, "reason": "DUPLICATE_UPDATE"}
        # Persist acknowledgement before side-effect replies to avoid duplicate command actions.
        connection.config = {**connection.config, "last_update_id": event["update_id"]}
        if event["kind"] == "callback":
            result = callback(db, context, event["callback_data"])
            db.commit()
            await client.answer_callback_query(
                event["callback_query_id"], "Đã xử lý trong workspace được cấp quyền."
            )
            await client.send_message(event["chat_id"], result)
            return {"command": "callback"}
        text = event.get("text") or ""
        if text.startswith("/"):
            command, _, argument = text.partition(" ")
            command = command.split("@")[0].lower()
            if command == "/pause":
                if context["person"].role != "admin":
                    raise HTTPException(403, "ADMIN_REQUIRED")
                context["route"].enabled = False
                answer = "Đã tạm dừng xử lý chat. Bật lại qua quản trị kết nối."
            elif command in {"/tasks", "/mine", "/today", "/start", "/help"}:
                query = select(Task).where(
                    Task.workspace_id == workspace.id,
                    Task.project_id == context["project_id"],
                    Task.status.notin_(["done", "cancelled"]),
                )
                if command == "/mine":
                    query = query.where(Task.owner_id == context["person"].id)
                if command == "/today":
                    from zoneinfo import ZoneInfo

                    query = query.where(
                        Task.due_date
                        == datetime.now(ZoneInfo(workspace.timezone)).date().isoformat()
                    )
                tasks = db.scalars(query.limit(10)).all()
                answer = "FOLLOWTHROUGH — /tasks /mine /today /ask câu hỏi /pause.\n" + "\n".join(
                    f"• {t.title} | {t.status} | {t.due_date or 'chưa có hạn'}\nID: {t.id}"
                    for t in tasks
                )
            elif command == "/ask":
                from app.assistant import AskInput, ask_workspace

                if not argument.strip():
                    raise HTTPException(422, "QUESTION_REQUIRED")
                answer = await asyncio.to_thread(
                    ask_workspace,
                    db,
                    context,
                    AskInput(
                        question=argument, consent_to_process=True, project_id=context["project_id"]
                    ),
                )
                answer = answer.answer
            else:
                answer = "Lệnh chưa hỗ trợ. Dùng /help; tin nhắn thường trong chat đã bật sẽ đi qua engine cam kết."
            db.commit()
            await client.send_message(event["chat_id"], answer[:4000])
            return {"command": command}
        if event.get("voice"):
            if not connection.config.get("voice_consent"):
                db.commit()
                await client.send_message(
                    event["chat_id"],
                    "Voice chưa được cấp consent. Nhờ chủ vận hành bật voice_consent hoặc gửi văn bản.",
                )
                return {"ignored": True, "reason": "VOICE_CONSENT_REQUIRED"}
            from app.audio import ASRConfig, transcribe_audio

            config = ASRConfig.from_environment()
            config.validate()
            file_id = event["voice"]["file_id"]
            data = await client.download_voice(file_id, max_bytes=15 * 1024 * 1024)
            transcript = await transcribe_audio(data, config)
            text = transcript.text
        if not text.strip():
            db.commit()
            return {"ignored": True}
        # Forwarded words do not make the forwarder owner/authority.
        actor = (
            None if event.get("metadata", {}).get("ownership_uncertain") else context["person"].id
        )
        occurred = datetime.fromisoformat(event["occurred_at"].replace("Z", "+00:00"))
        body = IngestInput(
            project_id=context["project_id"],
            text=text,
            occurred_at=occurred,
            timezone=workspace.timezone,
            actor_id=actor,
            source_type="manual",
            consent_to_process=True,
            fixture_mode=False,
            external_event_id=str(event["update_id"]),
        )
        result = enqueue(
            db,
            workspace,
            body,
            provider="telegram",
            object_id=f"{event['chat_id']}:{event['message_id']}",
            revision=str(event["occurred_at"]),
            kind="voice" if event.get("voice") else "message",
            channel_id=str(event["chat_id"]),
            thread_id=str(event.get("reply_to_message_id") or ""),
            metadata={
                "telegram_chat_id": event["chat_id"],
                "telegram_update_id": event["update_id"],
                "voice": bool(event.get("voice")),
                **event.get("metadata", {}),
            },
        )
        db.commit()
        await client.send_message(
            event["chat_id"],
            "Đã nhận nội dung, đang phân tích cam kết. Kết quả sẽ gửi lại trong chat; chưa coi là đã tạo việc.",
        )
        return result


def callback(db, context, value):
    parts = value.split(":")
    if len(parts) != 3 or parts[0] not in {"a", "r", "v", "u"}:
        raise HTTPException(422, "INVALID_TELEGRAM_ACTION")
    operation, row_id, raw_version = parts
    try:
        from uuid import UUID

        row_id = str(UUID(row_id))
        version = int(raw_version)
        if version < 0:
            raise ValueError()
    except (ValueError, TypeError):
        raise HTTPException(422, "INVALID_TELEGRAM_ACTION") from None
    if operation in {"a", "r"}:
        from app.engine import accept_proposal

        proposal = scoped(db, Proposal, row_id, context["workspace"].id, lock=True)
        if proposal.expected_version != (version or None) or proposal.status != "pending":
            raise HTTPException(409, "VERSION_CONFLICT")
        if context["person"].role != "admin":
            if (
                not proposal.target_id
                or scoped(db, Task, proposal.target_id, context["workspace"].id).owner_id
                != context["person"].id
            ):
                raise HTTPException(403, "REVIEW_AUTHORITY_REQUIRED")
        if operation == "r":
            proposal.status = "rejected"
            return "Đã bỏ qua đề xuất."
        task = accept_proposal(db, proposal, "telegram:" + context["person"].id)
        return "Đã duyệt. Task: " + (task.id if task else "không tạo task")
    task = scoped(db, Task, row_id, context["workspace"].id, lock=True)
    if operation == "u":
        if context["person"].role != "admin" and task.owner_id != context["person"].id:
            raise HTTPException(403, "UNDO_AUTHORITY_REQUIRED")
        task = undo(db, task.workspace_id, task.id, version, "telegram:" + context["person"].id)
    return f"{task.title}\nTrạng thái: {task.status}\nHạn: {task.due_date or 'chưa rõ'}\nID: {task.id}\nPhiên bản: {task.version}"


async def send_results(client, factory=SessionLocal):
    from followthrough_connectors.telegram import proposal_keyboard, task_keyboard

    with factory() as db:
        expire_stale_claims(db, "telegram", "telegram_delivery")
        # Filter claimed/delivered and undeliverable jobs in SQL; otherwise the oldest
        # 100 already-handled jobs fill the window and new results are never sent.
        connected = exists().where(
            IntegrationConnection.workspace_id == Job.workspace_id,
            IntegrationConnection.provider == "telegram",
            IntegrationConnection.external_workspace_id == SourceEvent.channel_id,
            IntegrationConnection.status == "connected",
        )
        deliverable_route = exists().where(
            ChannelRoute.workspace_id == Job.workspace_id,
            ChannelRoute.provider == "telegram",
            ChannelRoute.channel_id == SourceEvent.channel_id,
            ChannelRoute.enabled.is_(True),
        )
        jobs = db.scalars(
            select(Job)
            .join(SourceEvent, Job.source_event_id == SourceEvent.id)
            .where(
                SourceEvent.provider == "telegram",
                Job.state.in_(["succeeded", "failed"]),
                undelivered("telegram_delivery"),
                connected,
                deliverable_route,
            )
            .order_by(Job.next_run)
            .limit(100)
        ).all()
        for candidate in jobs:
            job = db.scalar(
                select(Job).where(Job.id == candidate.id)
                .with_for_update(skip_locked=True)
                .execution_options(populate_existing=True)
            )
            if job is None:
                continue
            result = dict(job.result or {})
            if result.get("telegram_delivery"):
                continue
            source = db.get(SourceEvent, job.source_event_id)
            connection = db.scalar(
                select(IntegrationConnection).where(
                    IntegrationConnection.workspace_id == job.workspace_id,
                    IntegrationConnection.provider == "telegram",
                    IntegrationConnection.external_workspace_id == source.channel_id,
                    IntegrationConnection.status == "connected",
                )
            )
            if not connection:
                continue
            route = db.scalar(
                select(ChannelRoute).where(
                    ChannelRoute.workspace_id == job.workspace_id,
                    ChannelRoute.provider == "telegram",
                    ChannelRoute.channel_id == source.channel_id,
                    ChannelRoute.enabled.is_(True),
                )
            )
            if not route:
                continue
            # At-most-once result notice: unknown send must not be repeated on restart.
            result = claim(result, "telegram_delivery")
            job.result = result
            db.commit()
            lines = [
                "Đã phân tích nội dung."
                if job.state == "succeeded"
                else "Chưa phân tích được nội dung. Mở Hub để xem lỗi/thử lại."
            ]
            keyboard = None
            for pid in result.get("proposal_ids", [])[:3]:
                proposal = scoped(db, Proposal, pid, job.workspace_id)
                lines.append(f"{proposal.operation}: {proposal.title} — {proposal.status}")
                if proposal.status == "pending":
                    keyboard = proposal_keyboard(proposal.id, proposal.expected_version or 0)
            for tid in result.get("task_ids", [])[:3]:
                task = scoped(db, Task, tid, job.workspace_id)
                lines.append(f"Task {task.id}: {task.title} | {task.status}")
                if keyboard is None:
                    keyboard = task_keyboard(task.id, task.version)
            try:
                await client.send_message(
                    int(source.channel_id), "\n".join(lines)[:4000], reply_markup=keyboard
                )
                job.result = {**result, "telegram_delivery": "sent"}
            except Exception:
                job.result = {**result, "telegram_delivery": "uncertain"}
            db.commit()
            return True
    return False


async def poll_once(client, factory=SessionLocal):
    with factory() as db:
        connections = db.scalars(
            select(IntegrationConnection).where(
                IntegrationConnection.provider == "telegram",
                IntegrationConnection.status == "connected",
            )
        ).all()
        offset = max((int(c.config.get("last_update_id", -1)) for c in connections), default=-1) + 1
    updates = await client.get_updates(offset=offset, timeout=15)
    for update in updates:
        try:
            await process_update(update, client, factory)
        except Exception:
            # No raw messages, token-containing URL or exception body logged.
            continue
    await send_results(client, factory)


def main():
    if not os.getenv("TELEGRAM_BOT_TOKEN"):
        raise SystemExit("TELEGRAM_SETUP_REQUIRED: configure bot token; no polling performed")

    async def run():
        client = telegram_client()
        try:
            await client.get_me()
            while True:
                try:
                    await poll_once(client)
                except Exception:
                    await asyncio.sleep(3)
        finally:
            await client.aclose()

    asyncio.run(run())


if __name__ == "__main__":
    main()
