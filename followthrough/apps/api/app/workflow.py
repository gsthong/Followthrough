"""One canonical mutation path for manual, AI review and trusted connectors."""

from datetime import UTC

from fastapi import HTTPException
from sqlalchemy import select, update

from app.db import Dependency, Evidence, Outbox, Person, Project, Task, TaskEvent, TaskEvidence, now
from app.schemas import TaskPatch

FIELDS = {"title", "description", "owner_id", "status", "due_date"}


def scoped(db, model, row_id, workspace_id, *, lock=False):
    statement = select(model).where(model.id == row_id, model.workspace_id == workspace_id)
    if lock:
        statement = statement.with_for_update()
    value = db.scalar(statement)
    if value is None:
        raise HTTPException(404, "NOT_FOUND")
    return value


def validate_patch(db, workspace_id, patch):
    normalized = TaskPatch.model_validate(patch).model_dump(mode="json", exclude_unset=True)
    for key in ("title", "description", "status"):
        if key in normalized and normalized[key] is None:
            raise HTTPException(422, "INVALID_PATCH")
    if "title" in normalized and not normalized["title"].strip():
        raise HTTPException(422, "INVALID_PATCH")
    if normalized.get("owner_id"):
        scoped(db, Person, normalized["owner_id"], workspace_id)
    return normalized


def record(db, task, operation, before, patch, actor, evidence_ids):
    db.add(
        TaskEvent(
            task_id=task.id,
            workspace_id=task.workspace_id,
            operation=operation,
            prior_version=task.version - 1,
            new_version=task.version,
            before=before,
            patch=patch,
            actor=actor,
            evidence_ids=evidence_ids,
        )
    )
    for evidence_id in evidence_ids:
        scoped(db, Evidence, evidence_id, task.workspace_id)
        if db.get(TaskEvidence, (task.id, evidence_id)) is None:
            db.add(TaskEvidence(task_id=task.id, evidence_id=evidence_id))
    # Same transaction owns task/history/outbox; no external success is invented.
    from app.db import IntegrationConnection

    connection = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.workspace_id == task.workspace_id,
            IntegrationConnection.provider == "trello",
            IntegrationConnection.status == "connected",
        )
    )
    enabled = bool(
        connection
        and connection.config.get("project_id") == task.project_id
        and connection.config.get("write_authorized")
        and not actor.startswith("trello-pull:")
    )
    destination = connection.config["list_id"] if enabled else "unconfigured"
    state = (
        "pending" if enabled else "synced" if actor.startswith("trello-pull:") else "not_connected"
    )
    if enabled:
        task.sync_state = "pending"
    db.add(
        Outbox(
            operation_key=f"{task.id}:{task.version}:trello:{destination}:{operation}",
            workspace_id=task.workspace_id,
            task_id=task.id,
            version=task.version,
            operation=operation,
            destination=destination,
            state=state,
        )
    )


def create_task(db, workspace_id, project_id, patch, actor, evidence_ids=None, source_at=None):
    scoped(db, Project, project_id, workspace_id)
    patch = validate_patch(db, workspace_id, patch)
    if not patch.get("title"):
        raise HTTPException(422, "TITLE_REQUIRED")
    evidence_ids = evidence_ids or []
    if not evidence_ids and not actor.startswith(("manual:", "seed:")):
        raise HTTPException(422, "EVIDENCE_REQUIRED")
    task = Task(
        workspace_id=workspace_id,
        project_id=project_id,
        **patch,
        due_precision="date" if patch.get("due_date") else "unknown",
        last_source_at=source_at,
    )
    db.add(task)
    db.flush()
    record(db, task, "CREATE", {}, patch, actor, evidence_ids)
    return task


def mutate(
    db,
    workspace_id,
    task_id,
    expected_version,
    patch,
    actor,
    *,
    operation="PATCH",
    evidence_ids=None,
    manual=False,
    source_at=None,
):
    task = scoped(db, Task, task_id, workspace_id, lock=True)
    if task.version != expected_version:
        raise HTTPException(409, "VERSION_CONFLICT")
    patch = validate_patch(db, workspace_id, patch)
    if source_at and task.last_source_at:
        old = (
            task.last_source_at.replace(tzinfo=UTC)
            if task.last_source_at.tzinfo is None
            else task.last_source_at
        )
        source_at = source_at.replace(tzinfo=UTC) if source_at.tzinfo is None else source_at
        if source_at < old and patch:
            raise HTTPException(409, "LATE_SOURCE_CONFLICT")
    if not manual and set(patch) & set(task.manual_locks):
        raise HTTPException(409, "MANUAL_LOCK_CONFLICT")
    claimed = db.execute(
        update(Task)
        .where(
            Task.id == task.id, Task.workspace_id == workspace_id, Task.version == expected_version
        )
        .values(version=expected_version + 1)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        raise HTTPException(409, "VERSION_CONFLICT")
    before = {key: getattr(task, key) for key in patch}
    for key, value in patch.items():
        setattr(task, key, value)
    if "due_date" in patch:
        task.due_precision = "date" if task.due_date else "unknown"
    if manual:
        task.manual_locks = sorted(set(task.manual_locks) | set(patch))
    if source_at:
        task.last_source_at = source_at
    task.version += 1
    task.updated_at = now()
    record(db, task, operation, before, patch, actor, evidence_ids or [])
    db.flush()
    return task


def undo(db, workspace_id, task_id, expected_version, actor):
    task = scoped(db, Task, task_id, workspace_id, lock=True)
    if task.version != expected_version:
        raise HTTPException(409, "VERSION_CONFLICT")
    event = db.scalar(
        select(TaskEvent)
        .where(TaskEvent.task_id == task.id, TaskEvent.workspace_id == workspace_id)
        .order_by(TaskEvent.new_version.desc())
        .limit(1)
    )
    if (
        event is None
        or event.operation in {"CREATE", "UNDO"}
        or not event.before
        or task.sync_state in {"pending", "reconciliation"}
    ):
        raise HTTPException(409, "UNDO_CONFLICT")
    return mutate(
        db, workspace_id, task.id, task.version, event.before, actor, operation="UNDO", manual=True
    )


def add_dependency(db, workspace_id, from_id, to_id, evidence_id=None):
    source = scoped(db, Task, from_id, workspace_id, lock=True)
    target = scoped(db, Task, to_id, workspace_id, lock=True)
    if source.project_id != target.project_id or from_id == to_id:
        raise HTTPException(422, "INVALID_DEPENDENCY")
    # Serialize DAG changes per project, not only per edge, to prevent concurrent cycles.
    scoped(db, Project, source.project_id, workspace_id, lock=True)
    edges = db.scalars(select(Dependency).where(Dependency.workspace_id == workspace_id)).all()
    graph = {}
    for edge in edges:
        graph.setdefault(edge.from_task_id, []).append(edge.to_task_id)
    seen, stack = set(), [to_id]
    while stack:
        node = stack.pop()
        if node == from_id:
            raise HTTPException(409, "DEPENDENCY_CYCLE")
        if node not in seen:
            seen.add(node)
            stack.extend(graph.get(node, []))
    if any(e.from_task_id == from_id and e.to_task_id == to_id for e in edges):
        return
    db.add(
        Dependency(
            workspace_id=workspace_id,
            from_task_id=from_id,
            to_task_id=to_id,
            evidence_id=evidence_id,
        )
    )
