"""Public projections, always tenant-scoped by callers."""

from sqlalchemy import select

from app.db import Dependency, Evidence, Job, Person, SourceEvent, TaskEvent, TaskEvidence


def workspace_json(workspace):
    return {k: getattr(workspace, k) for k in ("id", "name", "timezone", "automation_policy")}


def task_json(db, task):
    owner = db.get(Person, task.owner_id) if task.owner_id else None
    events = db.scalars(
        select(TaskEvent).where(
            TaskEvent.task_id == task.id, TaskEvent.workspace_id == task.workspace_id
        )
    ).all()
    deadline_changes = sum(
        1
        for ev in events
        if ev.operation in {"PATCH", "MANUAL_PATCH"}
        and isinstance(ev.patch, dict)
        and "due_date" in ev.patch
    )
    evidence_count = len(
        db.scalars(select(TaskEvidence.evidence_id).where(TaskEvidence.task_id == task.id)).all()
    )
    blocking_task_ids = [
        d.from_task_id
        for d in db.scalars(
            select(Dependency).where(
                Dependency.workspace_id == task.workspace_id, Dependency.to_task_id == task.id
            )
        ).all()
    ]
    drift_reasons = []
    if task.status not in {"done", "cancelled"}:
        if deadline_changes >= 2:
            drift_reasons.append(f"Dời hạn {deadline_changes} lần")
        elif deadline_changes == 1:
            drift_reasons.append("Đã dời hạn 1 lần")
        if task.status == "blocked":
            drift_reasons.append("Đang bị chặn")
        if blocking_task_ids:
            drift_reasons.append(f"Đang chặn {len(blocking_task_ids)} việc khác")
    if task.status not in {"done", "cancelled"} and (
        deadline_changes >= 2
        or (task.status == "blocked" and (deadline_changes >= 1 or len(blocking_task_ids) > 0))
    ):
        drift_risk = "high"
    elif task.status not in {"done", "cancelled"} and (
        deadline_changes == 1 or task.status == "blocked" or len(blocking_task_ids) > 0
    ):
        drift_risk = "medium"
    else:
        drift_risk = "none"
    return {
        k: getattr(task, k)
        for k in (
            "id",
            "workspace_id",
            "project_id",
            "title",
            "description",
            "owner_id",
            "status",
            "due_date",
            "due_precision",
            "version",
            "sync_state",
            "created_at",
            "updated_at",
            "manual_locks",
        )
    } | {
        "owner_name": owner.display_name
        if owner and owner.workspace_id == task.workspace_id
        else None,
        "deadline_changes": deadline_changes,
        "evidence_count": evidence_count,
        "blocking_task_ids": blocking_task_ids,
        "drift_risk": drift_risk,
        "drift_reasons": drift_reasons,
    }


def evidence_json(db, evidence):
    source = db.get(SourceEvent, evidence.source_event_id)
    return {
        k: getattr(evidence, k)
        for k in ("id", "source_event_id", "char_start", "char_end", "unavailable")
    } | {
        "quote": "" if evidence.unavailable else evidence.quote,
        "provider": source.provider,
        "occurred_at": source.occurred_at,
        "source_url": source.source_url,
    }


def task_detail(db, task):
    evidence = db.scalars(
        select(Evidence)
        .join(TaskEvidence, TaskEvidence.evidence_id == Evidence.id)
        .where(TaskEvidence.task_id == task.id, Evidence.workspace_id == task.workspace_id)
    ).all()
    events = db.scalars(
        select(TaskEvent)
        .where(TaskEvent.task_id == task.id, TaskEvent.workspace_id == task.workspace_id)
        .order_by(TaskEvent.created_at)
    ).all()
    dependencies = db.scalars(
        select(Dependency).where(
            Dependency.workspace_id == task.workspace_id, Dependency.from_task_id == task.id
        )
    ).all()
    return task_json(db, task) | {
        "evidence": [evidence_json(db, e) for e in evidence],
        "history": [
            {
                k: getattr(e, k)
                for k in (
                    "id",
                    "operation",
                    "prior_version",
                    "new_version",
                    "patch",
                    "before",
                    "actor",
                    "created_at",
                    "evidence_ids",
                )
            }
            for e in events
        ],
        "dependencies": [
            {
                "id": d.id,
                "from_task_id": d.from_task_id,
                "to_task_id": d.to_task_id,
                "to_task": d.to_task_id,
                "state": d.state,
            }
            for d in dependencies
        ],
    }


def proposal_json(db, proposal):
    evidence = (
        db.scalars(
            select(Evidence).where(
                Evidence.id.in_(proposal.evidence_ids),
                Evidence.workspace_id == proposal.workspace_id,
            )
        ).all()
        if proposal.evidence_ids
        else []
    )
    return {
        k: getattr(proposal, k)
        for k in (
            "id",
            "operation",
            "project_id",
            "target_id",
            "expected_version",
            "patch",
            "reason_codes",
            "status",
            "title",
            "uncertainties",
            "created_at",
        )
    } | {"evidence": [evidence_json(db, e) for e in evidence]}


def job_json(job):
    return {k: getattr(job, k) for k in ("id", "state", "attempts", "error", "result")}


def source_event_json(db, source: SourceEvent):
    actor = db.get(Person, source.actor_id) if source.actor_id else None
    job = db.scalar(
        select(Job).where(Job.source_event_id == source.id, Job.workspace_id == source.workspace_id)
    )
    evidences = db.scalars(
        select(Evidence)
        .where(
            Evidence.source_event_id == source.id,
            Evidence.workspace_id == source.workspace_id,
            Evidence.unavailable.is_(False),
        )
        .order_by(Evidence.char_start)
    ).all()
    return {
        "id": source.id,
        "project_id": source.project_id,
        "provider": source.provider,
        "kind": source.kind,
        "actor_id": source.actor_id,
        "actor_name": actor.display_name
        if actor and actor.workspace_id == source.workspace_id
        else None,
        "occurred_at": source.occurred_at,
        "received_at": source.received_at,
        "timezone": source.timezone,
        "text": "" if source.data.get("removed") else source.text,
        "fixture_mode": bool(source.data.get("fixture_mode")),
        "job": job_json(job) if job else None,
        "evidence": [
            {
                "id": e.id,
                "quote": e.quote,
                "char_start": e.char_start,
                "char_end": e.char_end,
            }
            for e in evidences
        ],
    }
