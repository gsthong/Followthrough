"""Authenticated workspace Server-Sent Events (SSE) stream for near-realtime UI refresh."""

from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.auth import current
from app.db import Decision, Job, Proposal, SourceEvent, Task, get_db

router = APIRouter()


def _iso_or_empty(value: datetime | str | None) -> str:
    if value is None:
        return ""
    return value.isoformat() if isinstance(value, datetime) else str(value)


def _workspace_watermark(db, workspace_id: str) -> dict:
    """Compute a lightweight indexed state signature scoped strictly to one workspace."""
    tasks_count, tasks_max_updated = db.execute(
        select(func.count(Task.id), func.max(Task.updated_at)).where(
            Task.workspace_id == workspace_id
        )
    ).one()
    proposals_count = (
        db.scalar(select(func.count(Proposal.id)).where(Proposal.workspace_id == workspace_id))
        or 0
    )
    pending_proposals = (
        db.scalar(
            select(func.count(Proposal.id)).where(
                Proposal.workspace_id == workspace_id, Proposal.status == "pending"
            )
        )
        or 0
    )
    active_jobs = (
        db.scalar(
            select(func.count(Job.id)).where(
                Job.workspace_id == workspace_id, Job.state.in_(["pending", "running", "retry"])
            )
        )
        or 0
    )
    succeeded_jobs = (
        db.scalar(
            select(func.count(Job.id)).where(
                Job.workspace_id == workspace_id, Job.state == "succeeded"
            )
        )
        or 0
    )
    sources_count = (
        db.scalar(
            select(func.count(SourceEvent.id)).where(SourceEvent.workspace_id == workspace_id)
        )
        or 0
    )
    decisions_count = (
        db.scalar(select(func.count(Decision.id)).where(Decision.workspace_id == workspace_id))
        or 0
    )

    max_ts = _iso_or_empty(tasks_max_updated)
    signature = "|".join(
        str(part)
        for part in (
            tasks_count,
            max_ts,
            proposals_count,
            pending_proposals,
            active_jobs,
            succeeded_jobs,
            sources_count,
            decisions_count,
        )
    )
    return {
        "workspace_id": workspace_id,
        "tasks_count": int(tasks_count or 0),
        "pending_proposals": int(pending_proposals),
        "active_jobs": int(active_jobs),
        "sources_count": int(sources_count),
        "decisions_count": int(decisions_count),
        "signature": signature,
    }


def _format_sse(event_name: str, payload: dict) -> str:
    return f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.get("/v1/events/stream")
async def stream_workspace_events(
    request: Request,
    once: bool = Query(default=False),
    context=Depends(current),
    db=Depends(get_db),
):
    workspace_id = context["workspace"].id
    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    initial = _workspace_watermark(db, workspace_id)

    async def event_generator():
        yield _format_sse("connected", initial)
        if once:
            return
        last_signature = initial["signature"]
        started_at = time.monotonic()
        last_keepalive = started_at
        while time.monotonic() - started_at < 300.0:
            if await request.is_disconnected():
                break
            await asyncio.sleep(1.2)
            if await request.is_disconnected():
                break
            with session_factory() as poll_db:
                snap = _workspace_watermark(poll_db, workspace_id)
            if snap["signature"] != last_signature:
                last_signature = snap["signature"]
                yield _format_sse("workspace_changed", snap)
                last_keepalive = time.monotonic()
            elif time.monotonic() - last_keepalive >= 20.0:
                yield ": keepalive\n\n"
                last_keepalive = time.monotonic()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )
