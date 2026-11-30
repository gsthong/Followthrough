"""Official Discord bot integration on shared canonical commitments.
Gateway uses discord.py, requires explicit privileged Message Content intent permission.
"""

import asyncio
import os

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import exists, select

from app.auth import current
from app.db import (
    ChannelRoute,
    Evidence,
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
from app.workflow import scoped

router = APIRouter()


class Enrollment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    guild_id: str = Field(pattern=r"^\d{5,25}$")
    channel_id: str = Field(pattern=r"^\d{5,25}$")
    user_id: str = Field(pattern=r"^\d{5,25}$")
    person_id: str
    project_id: str
    consent_to_process: bool


@router.post("/v1/integrations/discord/connect")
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
    scoped(db, Person, body.person_id, context["workspace"].id)
    from followthrough_connectors.discord import DiscordClient

    if not os.getenv("DISCORD_BOT_TOKEN"):
        raise HTTPException(503, "DISCORD_SETUP_REQUIRED")
    client = DiscordClient(os.getenv("DISCORD_BOT_TOKEN", ""))
    try:
        identity = await client.verify()
        await client.get_channel(body.channel_id, guild_id=body.guild_id)
    except Exception:
        raise HTTPException(503, "DISCORD_VERIFY_FAILED") from None
    finally:
        await client.aclose()
    existing = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.provider == "discord",
            IntegrationConnection.external_workspace_id == body.guild_id,
        )
    )
    if existing and existing.workspace_id != context["workspace"].id:
        raise HTTPException(409, "DISCORD_GUILD_ALREADY_BOUND")
    if existing is None:
        existing = IntegrationConnection(
            workspace_id=context["workspace"].id,
            provider="discord",
            external_workspace_id=body.guild_id,
        )
        db.add(existing)
    existing.status = "connected"
    existing.config = {
        "bot_user_id": str(identity["id"]),
        "consent": True,
        "message_content_required": True,
    }
    route = db.scalar(
        select(ChannelRoute).where(
            ChannelRoute.workspace_id == context["workspace"].id,
            ChannelRoute.provider == "discord",
            ChannelRoute.external_workspace_id == body.guild_id,
            ChannelRoute.channel_id == body.channel_id,
        )
    )
    if route is None:
        route = ChannelRoute(
            workspace_id=context["workspace"].id,
            project_id=body.project_id,
            provider="discord",
            external_workspace_id=body.guild_id,
            channel_id=body.channel_id,
        )
        db.add(route)
    route.enabled = True
    user = db.scalar(
        select(ExternalIdentity).where(
            ExternalIdentity.workspace_id == context["workspace"].id,
            ExternalIdentity.provider == "discord",
            ExternalIdentity.external_workspace_id == body.guild_id,
            ExternalIdentity.external_user_id == body.user_id,
        )
    )
    if user is None:
        user = ExternalIdentity(
            workspace_id=context["workspace"].id,
            provider="discord",
            external_workspace_id=body.guild_id,
            external_user_id=body.user_id,
            person_id=body.person_id,
        )
        db.add(user)
    user.verified = True
    db.commit()
    return {
        "provider": "discord",
        "status": "connected",
        "bot_verified": True,
        "gateway_live_verified": False,
        "message": "Đã kiểm tra bot/channel; mapping user do chủ vận hành cấp. Chưa chứng minh Gateway đã nhận tin nhắn thật.",
    }


def context_for(db, event):
    connection = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.provider == "discord",
            IntegrationConnection.external_workspace_id == event["guild_id"],
            IntegrationConnection.status == "connected",
        )
    )
    if connection is None:
        return None
    route = db.scalar(
        select(ChannelRoute).where(
            ChannelRoute.workspace_id == connection.workspace_id,
            ChannelRoute.provider == "discord",
            ChannelRoute.external_workspace_id == event["guild_id"],
            ChannelRoute.channel_id == event["channel_id"],
            ChannelRoute.enabled.is_(True),
        )
    )
    if route is None:
        return None
    user = db.scalar(
        select(ExternalIdentity).where(
            ExternalIdentity.workspace_id == connection.workspace_id,
            ExternalIdentity.provider == "discord",
            ExternalIdentity.external_workspace_id == event["guild_id"],
            ExternalIdentity.external_user_id == event["user_id"],
            ExternalIdentity.verified.is_(True),
        )
    )
    if user is None and event.get("kind") != "message_deleted":
        return None
    return {
        "connection": connection,
        "route": route,
        "person": scoped(db, Person, user.person_id, connection.workspace_id) if user else None,
        "workspace": db.get(Workspace, connection.workspace_id),
    }


def ingest_event(event, factory=SessionLocal):
    if event.get("metadata", {}).get("requires_read"):
        return {"ignored": True, "reason": "PARTIAL_EDIT_NEEDS_CONTEXT"}
    with factory() as db:
        context = context_for(db, event)
        if context is None:
            return {"ignored": True, "reason": "CHANNEL_OR_USER_NOT_ENROLLED"}
        workspace = context["workspace"]
        if event["kind"] == "message_deleted":
            db.scalar(select(Workspace).where(Workspace.id == workspace.id).with_for_update())
            sources = db.scalars(
                select(SourceEvent).where(
                    SourceEvent.workspace_id == workspace.id,
                    SourceEvent.provider == "discord",
                    SourceEvent.source_object_id == event["source_object_id"],
                )
            ).all()
            removed = []
            for source in sources:
                job = db.scalar(
                    select(Job).where(Job.source_event_id == source.id).with_for_update()
                )
                db.refresh(source, with_for_update=True)
                source.text = ""
                source.data = {**source.data, "removed": True}
                for evidence in db.scalars(
                    select(Evidence).where(
                        Evidence.workspace_id == workspace.id, Evidence.source_event_id == source.id
                    )
                ):
                    evidence.quote = ""
                    evidence.unavailable = True
                    removed.append(evidence.id)
                if job and job.state in ["pending", "running", "retry"]:
                    job.state = "failed"
                    job.error = "SOURCE_REMOVED"
                    job.lease_token = None
            for proposal in db.scalars(
                select(Proposal).where(
                    Proposal.workspace_id == workspace.id, Proposal.status == "pending"
                )
            ):
                if set(proposal.evidence_ids) & set(removed):
                    proposal.status = "rejected"
            db.commit()
            return {"removed": len(sources)}
        text = event.get("text") or ""
        if not text.strip():
            return {"ignored": True, "reason": "EMPTY_MESSAGE_CONTENT"}
        actor = (
            None if event.get("metadata", {}).get("ownership_uncertain") else context["person"].id
        )
        body = IngestInput(
            project_id=context["route"].project_id,
            text=text,
            occurred_at=event["occurred_at"],
            timezone=workspace.timezone,
            actor_id=actor,
            source_type="manual",
            consent_to_process=True,
            fixture_mode=False,
            external_event_id=event["event_id"],
        )
        result = enqueue(
            db,
            workspace,
            body,
            provider="discord",
            object_id=event["source_object_id"],
            revision=event["revision"],
            kind=event["kind"],
            channel_id=event["channel_id"],
            thread_id=event.get("thread_id"),
            metadata=event.get("metadata", {}),
        )
        db.commit()
        return result


async def send_results(client, factory=SessionLocal):
    with factory() as db:
        expire_stale_claims(db, "discord", "discord_delivery")
        # Filter claimed/delivered and undeliverable jobs in SQL; otherwise the oldest
        # 100 already-handled jobs fill the window and new results are never sent.
        deliverable_route = exists().where(
            ChannelRoute.workspace_id == Job.workspace_id,
            ChannelRoute.provider == "discord",
            ChannelRoute.channel_id == SourceEvent.channel_id,
            ChannelRoute.enabled.is_(True),
        )
        connected = exists().where(
            IntegrationConnection.workspace_id == Job.workspace_id,
            IntegrationConnection.provider == "discord",
            IntegrationConnection.status == "connected",
        )
        jobs = db.scalars(
            select(Job)
            .join(SourceEvent, SourceEvent.id == Job.source_event_id)
            .where(
                SourceEvent.provider == "discord",
                Job.state.in_(["succeeded", "failed"]),
                undelivered("discord_delivery"),
                deliverable_route,
                connected,
            )
            .order_by(Job.next_run)
            .limit(100)
        ).all()
        for candidate in jobs:
            job = db.scalar(
                select(Job)
                .where(Job.id == candidate.id)
                .with_for_update(skip_locked=True)
                .execution_options(populate_existing=True)
            )
            if job is None:
                continue
            result = dict(job.result or {})
            if result.get("discord_delivery"):
                continue
            source = db.get(SourceEvent, job.source_event_id)
            connection = db.scalar(
                select(IntegrationConnection).where(
                    IntegrationConnection.workspace_id == job.workspace_id,
                    IntegrationConnection.provider == "discord",
                    IntegrationConnection.status == "connected",
                )
            )
            route = db.scalar(
                select(ChannelRoute).where(
                    ChannelRoute.workspace_id == job.workspace_id,
                    ChannelRoute.provider == "discord",
                    ChannelRoute.channel_id == source.channel_id,
                    ChannelRoute.enabled.is_(True),
                )
            )
            if not connection or not route:
                continue
            result = claim(result, "discord_delivery")
            job.result = result
            db.commit()
            lines = [
                "Đã xử lý cam kết."
                if job.state == "succeeded"
                else "Chưa xử lý được cam kết; mở Hub để xem lỗi."
            ]
            from followthrough_connectors.discord import buttons

            components = None
            for pid in result.get("proposal_ids", [])[:3]:
                proposal = scoped(db, Proposal, pid, job.workspace_id)
                if proposal.status == "pending" and components is None:
                    components = buttons(proposal.id, proposal.expected_version or 0, proposal=True)
                lines.append(
                    f"{proposal.operation}: {proposal.title} — {proposal.status} | ID {proposal.id}"
                )
            for tid in result.get("task_ids", [])[:3]:
                task = scoped(db, Task, tid, job.workspace_id)
                lines.append(f"{task.title} | {task.status} | ID {task.id} | v{task.version}")
                if components is None:
                    components = buttons(task.id, task.version, proposal=False)
            try:
                await client.send_message(
                    source.channel_id,
                    "\n".join(lines)[:1900],
                    nonce=job.id.replace("-", "")[:25],
                    components=components,
                )
                job.result = {**result, "discord_delivery": "sent"}
            except Exception:
                job.result = {**result, "discord_delivery": "uncertain"}
            db.commit()
            return True
    return False


def normalize_sdk_message(message):
    """Keep provenance flags without copying forwarded snapshots/private history."""
    if message.guild is None or message.author.bot:
        return None
    data = {
        "id": str(message.id),
        "guild_id": str(message.guild.id),
        "channel_id": str(message.channel.id),
        "content": message.content,
        "timestamp": message.created_at.isoformat(),
        "author": {"id": str(message.author.id), "bot": message.author.bot},
    }
    webhook_id = getattr(message, "webhook_id", None)
    if webhook_id is not None:
        data["webhook_id"] = str(webhook_id)
    reference = getattr(message, "reference", None)
    if reference is not None:
        reference_type = getattr(reference, "type", 0)
        data["message_reference"] = {
            "type": getattr(reference_type, "value", reference_type),
            "message_id": str(reference.message_id) if reference.message_id else None,
        }
    # Snapshots establish forward provenance even when reference metadata is sparse.
    if getattr(message, "message_snapshots", None):
        data["message_reference"] = {**data.get("message_reference", {}), "type": 1}
    return {"t": "MESSAGE_CREATE", "d": data}


def main():
    import discord
    from followthrough_connectors.discord import DiscordClient, normalize_gateway_event

    token = os.getenv("DISCORD_BOT_TOKEN", "")
    if not token:
        raise SystemExit("DISCORD_SETUP_REQUIRED")
    if os.getenv("DISCORD_MESSAGE_CONTENT_ENABLED", "").lower() != "true":
        raise SystemExit("DISCORD_MESSAGE_CONTENT_PERMISSION_REQUIRED")
    intents = discord.Intents.none()
    intents.guilds = True
    intents.guild_messages = True
    intents.message_content = True
    bot = discord.Client(intents=intents, allowed_mentions=discord.AllowedMentions.none())
    api = DiscordClient(token)

    async def feedback():
        while not bot.is_closed():
            try:
                await send_results(api)
            except Exception:
                pass
            await asyncio.sleep(3)

    @bot.event
    async def on_ready():
        if not getattr(bot, "ft_feedback_started", False):
            bot.ft_feedback_started = True
            asyncio.create_task(feedback())

    async def deliver(payload):
        event = normalize_gateway_event(payload)
        if event is None:
            return
        try:
            await asyncio.to_thread(ingest_event, event)
        except Exception:
            pass

    @bot.event
    async def on_interaction(interaction):
        if interaction.type != discord.InteractionType.component or interaction.guild_id is None:
            return
        data = interaction.data or {}
        value = data.get("custom_id", "")
        if not isinstance(value, str) or len(value) > 100:
            return
        # Acknowledge promptly; canonical mutation remains authorized by mapped chat identity.
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            parts = value.split(":")
            if len(parts) != 3:
                raise HTTPException(422, "INVALID_MESSENGER_ACTION")

            def review():
                from app.messenger_actions import apply_action

                with SessionLocal() as db:
                    context = context_for(
                        db,
                        {
                            "guild_id": str(interaction.guild_id),
                            "channel_id": str(interaction.channel_id),
                            "user_id": str(interaction.user.id),
                            "kind": "interaction",
                        },
                    )
                    if context is None:
                        raise HTTPException(403, "CHANNEL_OR_USER_NOT_ENROLLED")
                    model = Proposal if parts[0] in {"a", "r"} else Task
                    subject = scoped(db, model, parts[1], context["workspace"].id)
                    if subject.project_id != context["route"].project_id:
                        raise HTTPException(403, "PROJECT_ROUTE_REQUIRED")
                    result = apply_action(
                        db,
                        context["workspace"].id,
                        context["person"],
                        parts[0],
                        parts[1],
                        parts[2],
                        "discord",
                    )
                    db.commit()
                    return result["message"]

            answer = await asyncio.to_thread(review)
        except HTTPException as exc:
            answer = (
                "Không có quyền thao tác trong kênh này."
                if exc.status_code == 403
                else "Dữ liệu đã đổi hoặc thao tác chưa hợp lệ; hãy kiểm tra phiên bản mới."
            )
        except Exception:
            answer = "Chưa xử lý được thao tác. Không có thành công giả được ghi nhận."
        await interaction.followup.send(
            answer[:1900], ephemeral=True, allowed_mentions=discord.AllowedMentions.none()
        )

    @bot.event
    async def on_message(message):
        payload = normalize_sdk_message(message)
        if payload is not None:
            await deliver(payload)

    @bot.event
    async def on_raw_message_edit(payload):
        await deliver({"t": "MESSAGE_UPDATE", "d": payload.data})

    @bot.event
    async def on_raw_message_delete(payload):
        if payload.guild_id is None:
            return
        await deliver(
            {
                "t": "MESSAGE_DELETE",
                "d": {
                    "id": str(payload.message_id),
                    "guild_id": str(payload.guild_id),
                    "channel_id": str(payload.channel_id),
                },
            }
        )

    try:
        bot.run(token, log_handler=None)
    finally:
        asyncio.run(api.aclose())


if __name__ == "__main__":
    main()
