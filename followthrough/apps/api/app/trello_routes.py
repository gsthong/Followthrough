"""Explicit authenticated Trello read handshake, opt-in writes and completion pull."""

import os

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.auth import current
from app.db import (
    Evidence,
    ExternalMapping,
    IntegrationConnection,
    Outbox,
    Project,
    SourceEvent,
    Task,
    get_db,
    now,
    uid,
)
from app.integration_bridge import admin, operator_grant
from app.workflow import mutate, scoped

router = APIRouter()


class Connect(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: str
    board_id: str = Field(pattern=r"^[0-9a-fA-F]{24}$")
    list_id: str = Field(pattern=r"^[0-9a-fA-F]{24}$")
    done_list_id: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{24}$")
    write_authorized: bool = False
    auto_pull: bool = False
    pull_interval_seconds: int = Field(default=60, ge=60, le=3600)
    consent_to_process: bool


def adapter(config):
    from followthrough_connectors.trello import TrelloAdapter, TrelloConfig

    key, token = os.getenv("TRELLO_API_KEY"), os.getenv("TRELLO_TOKEN")
    if not key or not token:
        raise HTTPException(503, "TRELLO_SETUP_REQUIRED")
    return TrelloAdapter(
        TrelloConfig(
            api_key=key,
            token=token,
            board_id=config["board_id"],
            list_id=config["list_id"],
            done_list_id=config.get("done_list_id"),
            write_authorized=config.get("write_authorized", False),
            timezone=config.get("timezone", "Asia/Ho_Chi_Minh"),
        )
    )


@router.post("/v1/integrations/trello/connect")
async def connect(
    body: Connect,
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
    config = body.model_dump(exclude={"consent_to_process"})
    config["timezone"] = context["workspace"].timezone
    client = adapter(config)
    try:
        verified = await client.verify()
    except Exception:
        raise HTTPException(503, "TRELLO_VERIFY_FAILED") from None
    finally:
        await client.aclose()
    conflict = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.provider == "trello",
            IntegrationConnection.external_workspace_id == body.board_id,
            IntegrationConnection.workspace_id != context["workspace"].id,
        )
    )
    if conflict:
        raise HTTPException(409, "TRELLO_BOARD_ALREADY_BOUND")
    connection = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.workspace_id == context["workspace"].id,
            IntegrationConnection.provider == "trello",
            IntegrationConnection.external_workspace_id == body.board_id,
        )
    )
    if connection is None:
        connection = IntegrationConnection(
            workspace_id=context["workspace"].id,
            provider="trello",
            external_workspace_id=body.board_id,
        )
        db.add(connection)
    connection.config = config
    connection.status = "connected"
    db.commit()
    return {
        "provider": "trello",
        "status": "connected",
        "read_verified": verified["read_verified"],
        "write_authorized": body.write_authorized,
        "write_verified": False,
        "message": "Đã xác minh quyền đọc. Quyền ghi chỉ được xác nhận sau thao tác thành công; không tạo card thử ngầm.",
    }


@router.post("/v1/integrations/trello/sync")
def queue_sync(context=Depends(current), db=Depends(get_db)):
    admin(context)
    connection = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.workspace_id == context["workspace"].id,
            IntegrationConnection.provider == "trello",
            IntegrationConnection.status == "connected",
        )
    )
    if not connection or not connection.config.get("write_authorized"):
        raise HTTPException(403, "TRELLO_WRITE_NOT_AUTHORIZED")
    count = 0
    for out in db.scalars(
        select(Outbox).where(
            Outbox.workspace_id == context["workspace"].id,
            Outbox.provider == "trello",
            Outbox.state == "not_connected",
        )
    ):
        task = scoped(db, Task, out.task_id, context["workspace"].id)
        if task.project_id != connection.config["project_id"]:
            continue
        out.destination = connection.config["list_id"]
        out.state = "pending"
        task.sync_state = "pending"
        count += 1
    db.commit()
    return {"queued": count, "message": "Đã xếp hàng đồng bộ; chưa có nghĩa Trello đã cập nhật."}


@router.post("/v1/integrations/trello/pull")
async def pull(context=Depends(current), db=Depends(get_db)):
    admin(context)
    connection = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.workspace_id == context["workspace"].id,
            IntegrationConnection.provider == "trello",
            IntegrationConnection.status == "connected",
        )
    )
    if not connection or not connection.config.get("done_list_id"):
        raise HTTPException(403, "TRELLO_COMPLETION_RULE_REQUIRED")
    client = adapter(connection.config)
    updated = 0
    try:
        mappings = db.scalars(
            select(ExternalMapping)
            .where(
                ExternalMapping.workspace_id == context["workspace"].id,
                ExternalMapping.provider == "trello",
                ExternalMapping.destination == connection.config["list_id"],
            )
            .limit(50)
        ).all()
        for mapping in mappings:
            remote = await client.read(mapping.external_id)
            task = scoped(db, Task, mapping.task_id, context["workspace"].id, lock=True)
            if task.project_id != connection.config["project_id"]:
                continue
            if (
                remote["status"] == "done"
                and not remote.get("archived")
                and task.status not in {"done", "cancelled"}
            ):
                if "status" in task.manual_locks:
                    continue
                import hashlib

                quote = __import__("json").dumps(
                    {
                        "external_id": remote["external_id"],
                        "status": remote["status"],
                        "remote_revision": remote.get("remote_revision"),
                    },
                    sort_keys=True,
                )
                stamp = now()
                source = SourceEvent(
                    workspace_id=task.workspace_id,
                    project_id=task.project_id,
                    provider="trello",
                    external_event_id=uid(),
                    source_object_id=mapping.external_id,
                    revision=remote.get("remote_revision") or uid(),
                    kind="trusted_completion",
                    actor_id=context["person"].id,
                    occurred_at=stamp,
                    timezone=context["workspace"].timezone,
                    text=quote,
                    source_url=mapping.external_url,
                    content_hash=hashlib.sha256(quote.encode()).hexdigest(),
                    data={
                        "done_list_id": connection.config["done_list_id"],
                        "remote_revision": remote.get("remote_revision"),
                    },
                )
                db.add(source)
                db.flush()
                evidence = Evidence(
                    workspace_id=task.workspace_id,
                    source_event_id=source.id,
                    quote=quote,
                    char_start=0,
                    char_end=len(quote),
                )
                db.add(evidence)
                db.flush()
                mutate(
                    db,
                    task.workspace_id,
                    task.id,
                    task.version,
                    {"status": "done"},
                    "trello-pull:" + context["person"].id,
                    operation="COMPLETE",
                    evidence_ids=[evidence.id],
                    source_at=stamp,
                )
                updated += 1
            # A read does not authorize overwriting remote human edits. Keep last-sync baseline.
            if (
                remote.get("remote_revision") != mapping.remote_revision
                and remote["status"] != "done"
            ):
                task.sync_state = "reconciliation"
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(503, "TRELLO_PULL_FAILED") from None
    finally:
        await client.aclose()
    return {
        "updated": updated,
        "message": "Chỉ áp dụng tín hiệu hoàn thành theo danh sách Done đã cấu hình; không suy ra từ tên danh sách khác.",
    }
