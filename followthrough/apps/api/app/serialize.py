"""Public projections, always tenant-scoped by callers."""

from collections import defaultdict

from sqlalchemy import func, select

from app.db import (
    Dependency,
    Evidence,
    ExternalMapping,
    Job,
    Person,
    SourceEvent,
    TaskEvent,
    TaskEvidence,
)


def workspace_json(workspace):
    return {k: getattr(workspace, k) for k in ("id", "name", "timezone", "automation_policy")}


def _format_task(task, owner, events, evidence_count, blocking_task_ids):
    deadline_changes = sum(
        1
        for ev in events
        if ev.operation in {"PATCH", "MANUAL_PATCH"}
        and isinstance(ev.patch, dict)
        and "due_date" in ev.patch
    )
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


def tasks_json(db, tasks):
    tasks = list(tasks)
    if not tasks:
        return []
    task_ids = [task.id for task in tasks]
    workspace_ids = {task.workspace_id for task in tasks}
    owner_ids = {task.owner_id for task in tasks if task.owner_id}
    people = (
        {
            p.id: p
            for p in db.scalars(
                select(Person).where(Person.id.in_(owner_ids), Person.workspace_id.in_(workspace_ids))
            )
        }
        if owner_ids
        else {}
    )
    events_by_task = defaultdict(list)
    for ev in db.scalars(
        select(TaskEvent).where(
            TaskEvent.task_id.in_(task_ids), TaskEvent.workspace_id.in_(workspace_ids)
        )
    ):
        events_by_task[ev.task_id].append(ev)
    evidence_counts = {
        task_id: count
        for task_id, count in db.execute(
            select(TaskEvidence.task_id, func.count(TaskEvidence.evidence_id))
            .where(TaskEvidence.task_id.in_(task_ids))
            .group_by(TaskEvidence.task_id)
        )
    }
    blocking_by_task = defaultdict(list)
    for dep in db.scalars(
        select(Dependency).where(
            Dependency.workspace_id.in_(workspace_ids), Dependency.to_task_id.in_(task_ids)
        )
    ):
        if dep.workspace_id == next((t.workspace_id for t in tasks if t.id == dep.to_task_id), None):
            blocking_by_task[dep.to_task_id].append(dep.from_task_id)
    return [
        _format_task(
            task,
            people.get(task.owner_id) if task.owner_id else None,
            events_by_task[task.id],
            evidence_counts.get(task.id, 0),
            blocking_by_task[task.id],
        )
        for task in tasks
    ]


def task_json(db, task):
    return tasks_json(db, [task])[0]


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
    mappings = db.scalars(
        select(ExternalMapping).where(
            ExternalMapping.workspace_id == task.workspace_id, ExternalMapping.task_id == task.id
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
        "external_links": [
            {
                "provider": m.provider,
                "external_url": m.external_url,
                "last_synced_version": m.last_synced_version,
            }
            for m in mappings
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
    } | {
        "clarification_options": proposal.clarification_options or {},
        "evidence": [evidence_json(db, e) for e in evidence],
    }


def job_json(job):
    return {k: getattr(job, k) for k in ("id", "state", "attempts", "error", "result")}


def _format_source_event(source: SourceEvent, actor, job, evidences):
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


def source_events_json(db, sources):
    sources = list(sources)
    if not sources:
        return []
    source_ids = [s.id for s in sources]
    workspace_ids = {s.workspace_id for s in sources}
    actor_ids = {s.actor_id for s in sources if s.actor_id}
    people = (
        {
            p.id: p
            for p in db.scalars(
                select(Person).where(Person.id.in_(actor_ids), Person.workspace_id.in_(workspace_ids))
            )
        }
        if actor_ids
        else {}
    )
    jobs = {
        j.source_event_id: j
        for j in db.scalars(
            select(Job).where(
                Job.source_event_id.in_(source_ids), Job.workspace_id.in_(workspace_ids)
            )
        )
    }
    evidences_by_source = defaultdict(list)
    for ev in db.scalars(
        select(Evidence)
        .where(
            Evidence.source_event_id.in_(source_ids),
            Evidence.workspace_id.in_(workspace_ids),
            Evidence.unavailable.is_(False),
        )
        .order_by(Evidence.char_start)
    ):
        evidences_by_source[ev.source_event_id].append(ev)
    return [
        _format_source_event(
            source,
            people.get(source.actor_id) if source.actor_id else None,
            jobs.get(source.id),
            evidences_by_source[source.id],
        )
        for source in sources
    ]


def source_event_json(db, source: SourceEvent):
    return source_events_json(db, [source])[0]
