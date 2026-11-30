"""Synthetic canonical graph tests, no network/model/production DB access."""

import json
from datetime import UTC, datetime

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth import create_demo
from app.db import Base, Dependency, Evidence, Proposal, SourceEvent, Task, TaskEvidence, Workspace
from app.project_graph import build_graph
from app.workflow import create_task


@pytest.fixture
def graph_workspace():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(engine, expire_on_commit=False)() as db:
        payload = create_demo(db)
        context = {"workspace": db.get(Workspace, payload["workspace"]["id"])}
        rows = list(db.scalars(select(Task).where(Task.workspace_id == payload["workspace"]["id"])))
        for row in rows:
            row.status = "open"
        db.flush()
        yield db, context, payload, rows
    engine.dispose()


def edge(db, workspace_id, dependent, prerequisite):
    db.add(
        Dependency(
            workspace_id=workspace_id,
            from_task_id=dependent.id,
            to_task_id=prerequisite.id,
            state="confirmed",
        )
    )
    db.flush()


def test_dependency_order_and_cancelled_prerequisite_requires_review(graph_workspace):
    db, context, payload, rows = graph_workspace
    edge(db, context["workspace"].id, rows[1], rows[0])
    rows[1].due_date = "2026-11-01"
    rows[0].due_date = "2026-12-01"
    db.flush()
    result = build_graph(db, context, payload["project"]["id"])
    analysis = result["analysis"]
    assert rows[0].id in analysis["ready_task_ids"]
    assert rows[1].id in analysis["blocked_task_ids"]
    order = [item["task_id"] for item in analysis["recommended_order"]]
    assert order.index(rows[0].id) < order.index(rows[1].id)
    rows[0].status = "cancelled"
    db.flush()
    analysis = build_graph(db, context, payload["project"]["id"])["analysis"]
    assert rows[1].id not in analysis["ready_task_ids"]
    assert (
        next(chain for chain in analysis["blocker_chains"] if chain["task_id"] == rows[1].id)[
            "reason"
        ]
        == "CANCELLED_PREREQUISITE_REQUIRES_REVIEW"
    )
    rows[0].status = "done"
    db.flush()
    assert (
        rows[1].id
        in build_graph(db, context, payload["project"]["id"])["analysis"]["ready_task_ids"]
    )


def test_cycle_reports_without_recursion_or_fake_schedule(graph_workspace):
    db, context, payload, rows = graph_workspace
    edge(db, context["workspace"].id, rows[0], rows[1])
    edge(db, context["workspace"].id, rows[1], rows[0])
    analysis = build_graph(db, context, payload["project"]["id"])["analysis"]
    assert analysis["cycles"]
    scheduled = {item["task_id"] for item in analysis["recommended_order"]}
    assert not {rows[0].id, rows[1].id} & scheduled
    assert any(chain["reason"] == "DEPENDENCY_CYCLE" for chain in analysis["blocker_chains"])


def test_tenant_negative_and_cross_scope_edges_never_leak(graph_workspace):
    db, context, payload, rows = graph_workspace
    other = create_demo(db)
    with pytest.raises(HTTPException) as error:
        build_graph(db, context, other["project"]["id"])
    assert error.value.status_code == 404
    other_task = db.scalar(select(Task).where(Task.workspace_id == other["workspace"]["id"]))
    other_task.title = "SECRET_OTHER_TENANT"
    edge(db, context["workspace"].id, rows[0], other_task)
    result = build_graph(db, context, payload["project"]["id"])
    assert "SECRET_OTHER_TENANT" not in json.dumps(result, ensure_ascii=False)
    assert other_task.id not in {node["id"] for node in result["nodes"]}
    assert rows[0].id in result["analysis"]["blocked_task_ids"]


def test_source_nodes_do_not_expose_private_quote_url_and_conflicts_are_reviewed(graph_workspace):
    db, context, payload, rows = graph_workspace
    source = SourceEvent(
        workspace_id=context["workspace"].id,
        project_id=payload["project"]["id"],
        provider="meeting",
        external_event_id="graph",
        source_object_id="graph",
        actor_id=None,
        occurred_at=datetime(2026, 11, 29, tzinfo=UTC),
        timezone="Asia/Ho_Chi_Minh",
        text="PRIVATE_RAW_QUOTE",
        source_url="https://private.invalid/source",
        content_hash="synthetic",
        data={},
    )
    db.add(source)
    db.flush()
    evidence = Evidence(
        workspace_id=source.workspace_id,
        source_event_id=source.id,
        quote=source.text,
        char_start=0,
        char_end=len(source.text),
    )
    db.add(evidence)
    db.flush()
    db.add(TaskEvidence(task_id=rows[0].id, evidence_id=evidence.id))
    for due in ("2026-12-01", "2026-12-02"):
        db.add(
            Proposal(
                workspace_id=source.workspace_id,
                project_id=source.project_id,
                operation="PATCH",
                target_id=rows[0].id,
                expected_version=rows[0].version,
                patch={"due_date": due},
                evidence_ids=[evidence.id],
                title="Change due",
                status="pending",
            )
        )
    db.flush()
    result = build_graph(db, context, payload["project"]["id"])
    serialized = json.dumps(result, ensure_ascii=False)
    assert "PRIVATE_RAW_QUOTE" not in serialized and "private.invalid" not in serialized
    assert rows[0].id not in result["analysis"]["orphan_task_ids"]
    assert result["analysis"]["conflicts"][0]["field"] == "due_date"
    evidence.unavailable = True
    db.flush()
    assert source.id not in {
        node["id"] for node in build_graph(db, context, payload["project"]["id"])["nodes"]
    }


def test_task_limit_and_priority_are_deterministic_read_only(graph_workspace):
    db, context, payload, rows = graph_workspace
    rows[0].due_date = "2026-11-30"
    rows[1].due_date = "2026-12-01"
    for index in range(105):
        create_task(
            db,
            context["workspace"].id,
            payload["project"]["id"],
            {"title": f"Extra {index}"},
            "manual:test",
        )
    db.flush()
    result = build_graph(db, context, payload["project"]["id"])
    assert len([node for node in result["nodes"] if node["type"] == "task"]) == 100
    assert result == build_graph(db, context, payload["project"]["id"])
    assert not db.dirty and not db.new and not db.deleted
