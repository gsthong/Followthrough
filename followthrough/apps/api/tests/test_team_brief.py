"""Synthetic SQLite project coordination tests; no models, network or writes by service."""

from datetime import date

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth import create_demo
from app.db import Base, Dependency, Proposal, Task, TaskEvent, Workspace
from app.team_brief import coordination


@pytest.fixture
def workspace():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(engine, expire_on_commit=False)() as db:
        payload = create_demo(db)
        context = {"workspace": db.get(Workspace, payload["workspace"]["id"])}
        yield db, context, payload
    engine.dispose()


def test_cross_tenant_project_not_visible(workspace):
    db, context, payload = workspace
    other = create_demo(db)
    with pytest.raises(HTTPException) as error:
        coordination(db, context, other["project"]["id"])
    assert error.value.status_code == 404


def test_cross_tenant_task_and_proposal_excluded(workspace):
    db, context, payload = workspace
    other = create_demo(db)
    task = db.scalar(select(Task).where(Task.workspace_id == other["workspace"]["id"]))
    task.title = "PRIVATE_OTHER_TENANT"
    db.add(
        Proposal(
            workspace_id=other["workspace"]["id"],
            project_id=other["project"]["id"],
            operation="PATCH",
            target_id=task.id,
            patch={"due_date": "2026-12-01"},
            evidence_ids=[],
            title="PRIVATE_OTHER_TENANT",
            status="pending",
        )
    )
    db.flush()
    import json

    result = coordination(db, context, payload["project"]["id"], today=date(2026, 11, 29))
    assert "PRIVATE_OTHER_TENANT" not in json.dumps(result, ensure_ascii=False)


def test_drift_counts_actual_changes_not_noop_and_drafts_are_unsent(workspace):
    db, context, payload = workspace
    task = db.scalar(select(Task).where(Task.workspace_id == payload["workspace"]["id"]))
    task.owner_id = None
    task.due_date = "2026-11-20"
    for index, (before, after) in enumerate(
        [("2026-11-18", "2026-11-19"), ("2026-11-19", "2026-11-20"), ("2026-11-20", "2026-11-20")],
        1,
    ):
        db.add(
            TaskEvent(
                workspace_id=task.workspace_id,
                task_id=task.id,
                operation="PATCH",
                prior_version=index,
                new_version=index + 1,
                before={"due_date": before},
                patch={"due_date": after},
                actor="manual:test",
                evidence_ids=[],
            )
        )
    db.flush()
    result = coordination(db, context, payload["project"]["id"], today=date(2026, 11, 29))
    assert next(row for row in result["drifting"] if row["id"] == task.id)["deadline_changes"] == 2
    draft = next(row for row in result["followup_drafts"] if row["task_id"] == task.id)
    assert set(draft["reasons"]) >= {"NEEDS_OWNER", "OVERDUE", "DEADLINE_DRIFT"}
    assert draft["sent"] is False and draft["draft"].startswith("BẢN NHÁP")
    assert not db.dirty and not db.new and not db.deleted


def test_conflicting_pending_values_group_for_review_without_overwrite(workspace):
    db, context, payload = workspace
    task = db.scalar(select(Task).where(Task.workspace_id == payload["workspace"]["id"]))
    original = task.due_date
    for due in ("2026-12-01", "2026-12-02"):
        db.add(
            Proposal(
                workspace_id=task.workspace_id,
                project_id=task.project_id,
                operation="PATCH",
                target_id=task.id,
                expected_version=task.version,
                patch={"due_date": due},
                evidence_ids=[],
                title=task.title,
                status="pending",
            )
        )
    db.flush()
    result = coordination(db, context, payload["project"]["id"])
    group = next(row for row in result["review_queue"] if row["target_id"] == task.id)
    assert group["requires_review"] is True
    conflict = next(row for row in group["conflicts"] if row["field"] == "due_date")
    assert {item["value"] for item in conflict["alternatives"]} == {"2026-12-01", "2026-12-02"}
    assert task.due_date == original
    assert not db.dirty and not db.new


def test_dependency_blocking_and_workload_are_counts_not_capacity(workspace):
    db, context, payload = workspace
    rows = list(db.scalars(select(Task).where(Task.workspace_id == payload["workspace"]["id"])))
    db.add(
        Dependency(
            workspace_id=rows[0].workspace_id,
            from_task_id=rows[0].id,
            to_task_id=rows[1].id,
            state="confirmed",
        )
    )
    rows[0].status = "open"
    db.flush()
    result = coordination(db, context, payload["project"]["id"])
    blocked = next(row for row in result["blocked"] if row["id"] == rows[0].id)
    assert blocked["waiting_on_task_ids"] == [rows[1].id]
    assert sum(row["counts"]["open"] for row in result["workload"]) == 3
    assert "không phải điểm năng suất" in result["notice"]


def test_cancelled_prerequisite_keeps_dependent_blocked_like_graph(workspace):
    from app.project_graph import build_graph

    db, context, payload = workspace
    rows = list(db.scalars(select(Task).where(Task.workspace_id == payload["workspace"]["id"])))
    dependent, prerequisite = rows[0], rows[1]
    db.add(
        Dependency(
            workspace_id=dependent.workspace_id,
            from_task_id=dependent.id,
            to_task_id=prerequisite.id,
            state="confirmed",
        )
    )
    dependent.status = "open"
    prerequisite.status = "cancelled"
    db.flush()
    result = coordination(db, context, payload["project"]["id"])
    blocked = next(row for row in result["blocked"] if row["id"] == dependent.id)
    assert blocked["waiting_on_task_ids"] == [prerequisite.id]
    graph = build_graph(db, context, payload["project"]["id"])
    assert dependent.id in graph["analysis"]["blocked_task_ids"]
    prerequisite.status = "done"
    db.flush()
    result = coordination(db, context, payload["project"]["id"])
    assert dependent.id not in {row["id"] for row in result["blocked"]}
