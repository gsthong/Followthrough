"""Normalized durable ingestion; no provider calls inside HTTP acknowledgement."""

import hashlib
from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select

from app.config import settings
from app.db import Job, Person, Project, SourceEvent, Workspace, now
from app.fixtures import fixture_step
from app.workflow import scoped


def enqueue(
    db,
    workspace,
    body,
    *,
    provider=None,
    object_id=None,
    revision="1",
    kind="message",
    channel_id=None,
    thread_id=None,
    metadata=None,
):
    if not body.consent_to_process:
        raise HTTPException(403, "CONSENT_REQUIRED")
    scoped(db, Project, body.project_id, workspace.id)
    if body.actor_id:
        scoped(db, Person, body.actor_id, workspace.id)
    if not body.text.strip():
        raise HTTPException(422, "EMPTY_SOURCE")
    seeded_demo = workspace.synthetic and getattr(workspace, "kind", "demo") == "demo"
    if body.fixture_mode and (not seeded_demo or not fixture_step(body.text)):
        raise HTTPException(422, "FIXTURE_INPUT_NOT_ALLOWED")
    if not body.fixture_mode and not settings.llm_configured:
        raise HTTPException(503, "AI_UNAVAILABLE")
    provider = provider or body.source_type
    external_id = body.external_event_id or str(uuid4())
    existing = db.scalar(
        select(SourceEvent).where(
            SourceEvent.workspace_id == workspace.id,
            SourceEvent.provider == provider,
            or_(
                SourceEvent.external_event_id == external_id,
                and_(
                    SourceEvent.source_object_id == (object_id or external_id),
                    SourceEvent.revision == revision,
                ),
            ),
        )
    )
    if existing:
        if existing.content_hash != hashlib.sha256(body.text.encode()).hexdigest():
            raise HTTPException(409, "IDEMPOTENCY_CONTENT_CONFLICT")
        job = db.scalar(
            select(Job).where(Job.source_event_id == existing.id, Job.workspace_id == workspace.id)
        )
        return {
            "job_id": job.id,
            "source_event_id": existing.id,
            "model_status": "DEMO_FIXTURE" if body.fixture_mode else "QUEUED",
        }
    db.scalar(select(Workspace).where(Workspace.id == workspace.id).with_for_update())
    recent = db.scalar(
        select(func.count(SourceEvent.id)).where(
            SourceEvent.workspace_id == workspace.id,
            SourceEvent.received_at >= now() - timedelta(minutes=1),
        )
    )
    active = db.scalar(
        select(func.count(Job.id)).where(
            Job.workspace_id == workspace.id, Job.state.in_(["pending", "running", "retry"])
        )
    )
    if recent >= settings.rate_limit_per_minute or active >= 10:
        raise HTTPException(429, "WORKSPACE_CAPTURE_LIMIT")
    source = SourceEvent(
        workspace_id=workspace.id,
        project_id=body.project_id,
        provider=provider,
        external_event_id=external_id,
        source_object_id=object_id or external_id,
        revision=revision,
        actor_id=body.actor_id,
        occurred_at=body.occurred_at,
        timezone=body.timezone,
        text=body.text,
        content_hash=hashlib.sha256(body.text.encode()).hexdigest(),
        kind=kind,
        channel_id=channel_id,
        thread_id=thread_id,
        data={"fixture_mode": body.fixture_mode, **(metadata or {})},
    )
    db.add(source)
    db.flush()
    job = Job(workspace_id=workspace.id, source_event_id=source.id)
    db.add(job)
    db.flush()
    return {
        "job_id": job.id,
        "source_event_id": source.id,
        "model_status": "DEMO_FIXTURE" if body.fixture_mode else "QUEUED",
    }
