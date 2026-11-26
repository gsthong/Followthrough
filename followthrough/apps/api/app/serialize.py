"""Public projections, always tenant-scoped by callers."""

from sqlalchemy import select

from app.db import Dependency, Evidence, Person, SourceEvent, TaskEvent, TaskEvidence


def workspace_json(workspace):
    return {k: getattr(workspace, k) for k in ("id", "name", "timezone", "automation_policy")}


def task_json(db, task):
    owner = db.get(Person, task.owner_id) if task.owner_id else None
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
        else None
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
