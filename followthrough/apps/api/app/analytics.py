"""Read-only execution analytics computed directly from canonical database state (FR18)."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.auth import current
from app.db import (
    Evidence,
    Job,
    Project,
    Proposal,
    SourceEvent,
    Task,
    TaskEvent,
    TaskEvidence,
    get_db,
)
from app.workflow import scoped

router = APIRouter()


def compute_analytics(db, workspace, *, project_id: str | None = None, today=None) -> dict:
    if project_id:
        scoped(db, Project, project_id, workspace.id)
    tz = ZoneInfo(workspace.timezone)
    local_today = today or datetime.now(tz).date()

    task_query = select(Task).where(Task.workspace_id == workspace.id)
    if project_id:
        task_query = task_query.where(Task.project_id == project_id)
    tasks = list(db.scalars(task_query).all())
    task_ids = [t.id for t in tasks]

    by_status = {"open": 0, "in_progress": 0, "blocked": 0, "done": 0, "cancelled": 0}
    for task in tasks:
        if task.status in by_status:
            by_status[task.status] += 1

    total_tasks = len(tasks)
    active_denominator = max(0, total_tasks - by_status["cancelled"])
    completion_rate = round(by_status["done"] / active_denominator, 4) if active_denominator else 0.0

    # Available evidence grounding across workspace/project tasks
    grounded_task_ids: set[str] = set()
    if task_ids:
        ev_rows = db.execute(
            select(TaskEvidence.task_id, Evidence, SourceEvent)
            .join(Evidence, TaskEvidence.evidence_id == Evidence.id)
            .join(SourceEvent, SourceEvent.id == Evidence.source_event_id)
            .where(
                TaskEvidence.task_id.in_(task_ids),
                Evidence.workspace_id == workspace.id,
                SourceEvent.workspace_id == workspace.id,
                Evidence.unavailable.is_(False),
            )
        ).all()
        for tid, _ev, src in ev_rows:
            if not (src.data and src.data.get("removed")):
                grounded_task_ids.add(tid)

    evidence_grounded_tasks = len(grounded_task_ids)
    evidence_coverage_rate = round(evidence_grounded_tasks / total_tasks, 4) if total_tasks else 0.0

    # Task events for duplicates_avoided (PATCH + LINK_EVIDENCE), drifting_tasks, and weekly_activity
    task_events = (
        list(
            db.scalars(
                select(TaskEvent).where(
                    TaskEvent.workspace_id == workspace.id,
                    TaskEvent.task_id.in_(task_ids),
                )
            ).all()
        )
        if task_ids
        else []
    )
    duplicates_avoided = sum(
        1 for ev in task_events if ev.operation in {"PATCH", "LINK_EVIDENCE"}
    )

    due_changes: defaultdict[str, int] = defaultdict(int)
    for ev in task_events:
        if (
            isinstance(ev.patch, dict)
            and isinstance(ev.before, dict)
            and "due_date" in ev.patch
            and "due_date" in ev.before
            and ev.patch["due_date"] != ev.before["due_date"]
        ):
            due_changes[ev.task_id] += 1

    drifting_tasks = sum(
        1
        for task in tasks
        if task.status not in {"done", "cancelled"} and due_changes[task.id] >= 2
    )

    # Proposal outcomes
    prop_query = select(Proposal).where(Proposal.workspace_id == workspace.id)
    if project_id:
        prop_query = prop_query.where(Proposal.project_id == project_id)
    proposals = list(db.scalars(prop_query).all())
    p_pending = sum(1 for p in proposals if p.status == "pending")
    p_accepted = sum(1 for p in proposals if p.status == "accepted")
    p_rejected = sum(1 for p in proposals if p.status == "rejected")
    reviewed_total = p_accepted + p_rejected
    approval_rate = round(p_accepted / reviewed_total, 4) if reviewed_total else 0.0

    # Sources & jobs breakdown
    src_query = select(SourceEvent).where(SourceEvent.workspace_id == workspace.id)
    if project_id:
        src_query = src_query.where(SourceEvent.project_id == project_id)
    sources = list(db.scalars(src_query).all())
    active_sources = [s for s in sources if not (s.data and s.data.get("removed"))]
    source_ids = [s.id for s in sources]
    sources_by_provider: defaultdict[str, int] = defaultdict(int)
    for src in active_sources:
        sources_by_provider[src.provider] += 1

    jobs = (
        list(
            db.scalars(
                select(Job).where(Job.workspace_id == workspace.id, Job.source_event_id.in_(source_ids))
            ).all()
        )
        if source_ids
        else []
    )
    jobs_succeeded = sum(1 for j in jobs if j.state == "succeeded")
    jobs_failed = sum(1 for j in jobs if j.state == "failed")

    # Last 4 Monday-anchored ISO weeks
    current_monday = local_today - timedelta(days=local_today.weekday())
    week_starts = [current_monday - timedelta(weeks=3 - i) for i in range(4)]
    weekly_buckets = {
        ws_day: {"week_start": ws_day.isoformat(), "created": 0, "completed": 0, "updates_merged": 0}
        for ws_day in week_starts
    }

    def _week_key(dt: datetime | None):
        if dt is None:
            return None
        aware = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt
        d = aware.astimezone(tz).date()
        return d - timedelta(days=d.weekday())

    for task in tasks:
        wk = _week_key(task.created_at)
        if wk in weekly_buckets:
            weekly_buckets[wk]["created"] += 1

    for ev in task_events:
        wk = _week_key(ev.created_at)
        if wk not in weekly_buckets:
            continue
        if ev.operation == "COMPLETE" or (
            isinstance(ev.patch, dict) and ev.patch.get("status") == "done"
        ):
            weekly_buckets[wk]["completed"] += 1
        elif ev.operation in {"PATCH", "LINK_EVIDENCE"}:
            weekly_buckets[wk]["updates_merged"] += 1

    return {
        "total_tasks": total_tasks,
        "by_status": by_status,
        "completion_rate": completion_rate,
        "evidence_grounded_tasks": evidence_grounded_tasks,
        "evidence_coverage_rate": evidence_coverage_rate,
        "duplicates_avoided": duplicates_avoided,
        "drifting_tasks": drifting_tasks,
        "proposals": {
            "pending": p_pending,
            "accepted": p_accepted,
            "rejected": p_rejected,
            "approval_rate": approval_rate,
        },
        "sources_total": len(active_sources),
        "sources_by_provider": dict(sources_by_provider),
        "jobs_succeeded": jobs_succeeded,
        "jobs_failed": jobs_failed,
        "weekly_activity": [weekly_buckets[w] for w in week_starts],
        "notice": "Số liệu đo trực tiếp từ cơ sở dữ liệu trong phạm vi không gian hiện tại; không tự suy diễn năng suất cá nhân.",
    }


@router.get("/v1/analytics")
def workspace_analytics(
    project_id: str | None = Query(default=None, max_length=36),
    context=Depends(current),
    db=Depends(get_db),
):
    return compute_analytics(db, context["workspace"], project_id=project_id)
