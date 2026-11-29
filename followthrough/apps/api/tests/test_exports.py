"""Offline authenticated handover: scope, pending separation, removed evidence."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth import create_demo, current
from app.db import (
    Base,
    Evidence,
    Proposal,
    SourceEvent,
    Task,
    TaskEvidence,
    Workspace,
    get_db,
    now,
    uid,
)
from app.exports import router


@pytest.fixture
def exported(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'exports.sqlite'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        first, second = create_demo(db), create_demo(db)
    app = FastAPI()
    app.include_router(router)

    def context():
        with factory() as db:
            yield {"workspace": db.get(Workspace, first["workspace"]["id"])}

    def database():
        with factory() as db:
            yield db

    app.dependency_overrides[current] = context
    app.dependency_overrides[get_db] = database
    with TestClient(app) as client:
        yield client, factory, first, second
    engine.dispose()


def test_project_scope_and_canonical_groups(exported):
    client, _, first, second = exported
    response = client.get(f"/v1/projects/{first['project']['id']}/handover")
    assert response.status_code == 200
    data = response.json()
    tasks = [task for group in data["groups"].values() for task in group]
    assert len(tasks) == 3
    assert all(task["workspace_id"] == first["workspace"]["id"] for task in tasks)
    assert all(task["requester_id"] is None and "requester" in task["unknowns"] for task in tasks)
    assert len(data["groups"]["blocked"]) == 1
    assert data["destination_contract"]["jira"] == "not_configured"
    assert client.get(f"/v1/projects/{second['project']['id']}/handover").status_code == 404
    assert client.get(f"/v1/projects/{second['project']['id']}/handover.md").status_code == 404


def test_pending_never_becomes_confirmed_task(exported):
    client, factory, first, _ = exported
    with factory() as db:
        proposal = Proposal(
            workspace_id=first["workspace"]["id"],
            project_id=first["project"]["id"],
            operation="CREATE",
            patch={"title": "Not accepted"},
            evidence_ids=[],
            title="Not accepted",
            status="pending",
        )
        db.add(proposal)
        db.commit()
        proposal_id = proposal.id
    data = client.get(f"/v1/projects/{first['project']['id']}/handover").json()
    assert sum(len(group) for group in data["groups"].values()) == 3
    assert data["pending_proposals"][0]["id"] == proposal_id
    assert data["pending_proposals"][0]["committed"] is False
    markdown = client.get(f"/v1/projects/{first['project']['id']}/handover.md")
    assert markdown.status_code == 200 and markdown.headers["content-type"].startswith("text/plain")
    assert markdown.headers["cache-control"] == "no-store"
    assert "Đề xuất đang chờ" in markdown.text and "Not accepted" in markdown.text


def test_removed_quotes_redacted_and_markdown_escaped(exported):
    client, factory, first, second = exported
    with factory() as db:
        task = db.scalar(select(Task).where(Task.workspace_id == first["workspace"]["id"]))
        task.title = "<script>alert(1)</script> [link](https://evil.invalid)"
        source = SourceEvent(
            workspace_id=task.workspace_id,
            project_id=task.project_id,
            provider="slack",
            external_event_id=uid(),
            source_object_id="C:1",
            revision="1",
            occurred_at=now(),
            timezone="UTC",
            text="removed private quote",
            content_hash="synthetic",
            source_url="https://private.invalid/source",
            data={"removed": True},
        )
        db.add(source)
        db.flush()
        evidence = Evidence(
            workspace_id=task.workspace_id,
            source_event_id=source.id,
            quote="removed private quote",
            char_start=0,
            char_end=21,
            unavailable=False,
        )
        db.add(evidence)
        db.flush()
        db.add(TaskEvidence(task_id=task.id, evidence_id=evidence.id))
        # Even malformed cross-tenant task-evidence linkage cannot export other tenant quote.
        foreign = SourceEvent(
            workspace_id=second["workspace"]["id"],
            project_id=second["project"]["id"],
            provider="manual",
            external_event_id=uid(),
            source_object_id="foreign",
            occurred_at=now(),
            timezone="UTC",
            text="foreign secret",
            content_hash="synthetic",
        )
        db.add(foreign)
        db.flush()
        bad = Evidence(
            workspace_id=task.workspace_id,
            source_event_id=foreign.id,
            quote="foreign secret",
            char_start=0,
            char_end=14,
        )
        db.add(bad)
        db.flush()
        db.add(TaskEvidence(task_id=task.id, evidence_id=bad.id))
        db.commit()
    data = client.get(f"/v1/projects/{first['project']['id']}/handover").json()
    evidence = [e for group in data["groups"].values() for task in group for e in task["evidence"]]
    assert len(evidence) == 1 and evidence[0]["unavailable"] is True
    assert evidence[0]["quote"] == "" and evidence[0]["source_url"] is None
    markdown = client.get(f"/v1/projects/{first['project']['id']}/handover.md").text
    assert "removed private quote" not in markdown and "foreign secret" not in markdown
    assert "<script>" not in markdown and "[link](" not in markdown
    assert "&lt;script&gt;" in markdown
