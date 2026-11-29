"""Offline nth-merge regressions: negation, relative dates, ambiguous aliases.

No provider calls, private environment reads, or production DB access.
"""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import create_demo, token_hash
from app.db import (
    Base,
    Decision,
    Person,
    Project,
    Proposal,
    SessionToken,
    SourceEvent,
    Task,
    TaskEvent,
    Workspace,
    get_db,
)
from app.engine import _resolve_person_ref, process_extraction
from app.extraction import resolve_date
from app.main import app
from app.memory import conversation_memory
from app.schemas import Extraction


@pytest.mark.parametrize(
    "anchor,phrase,expected",
    [
        ("2026-11-23", "thứ năm tuần sau", "2026-12-03"),
        ("2026-11-23", "thứ năm tuần tới", "2026-12-03"),
        ("2026-11-25", "thứ sáu tuần sau", "2026-12-04"),
    ],
)
def test_next_calendar_week_is_not_later_this_week(anchor, phrase, expected):
    source_time = datetime.fromisoformat(anchor).replace(hour=3, tzinfo=UTC)
    resolved, unknowns = resolve_date(phrase, source_time, "Asia/Ho_Chi_Minh")
    assert resolved == expected
    assert unknowns == []


def test_ambiguous_vietnamese_alias_does_not_guess_owner():
    people = {
        "person-1": SimpleNamespace(id="person-1", display_name="Đặng An", aliases=["An"]),
        "person-2": SimpleNamespace(id="person-2", display_name="An", aliases=[]),
    }
    assert _resolve_person_ref("anh An", people) is None
    assert _resolve_person_ref("@An", people) is None
    assert _resolve_person_ref("person-1", people) == "person-1"


def test_unique_vietnamese_alias_and_honorific_resolve_without_new_identity():
    people = {
        "person-1": SimpleNamespace(id="person-1", display_name="Nguyễn Tuấn", aliases=["Tuấn"])
    }
    assert _resolve_person_ref("anh Tuan", people) == "person-1"
    assert _resolve_person_ref("@Tuấn", people) == "person-1"
    assert _resolve_person_ref("Người chưa xác minh", people) is None


@pytest.mark.parametrize(
    "source_text,model_statement",
    [
        ("Nhóm chưa chốt dùng PostgreSQL.", "Nhóm chốt dùng PostgreSQL."),
        ("Nhóm không chọn MongoDB.", "Nhóm chọn MongoDB."),
    ],
)
def test_model_cannot_reverse_negated_source_into_confirmed_decision(source_text, model_statement):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with sessionmaker(engine, expire_on_commit=False)() as db:
            payload = create_demo(db)
            source = SourceEvent(
                workspace_id=payload["workspace"]["id"],
                project_id=payload["project"]["id"],
                provider="meeting",
                external_event_id="synthetic-negated-decision",
                source_object_id="synthetic-negated-decision",
                revision="1",
                actor_id=payload["person"]["id"],
                occurred_at=datetime(2026, 11, 29, 3, tzinfo=UTC),
                timezone="Asia/Ho_Chi_Minh",
                text=source_text,
                content_hash="synthetic-test-only",
                data={},
            )
            db.add(source)
            db.flush()
            process_extraction(db, source, Extraction(items=[], decisions=[model_statement]))
            db.flush()
            persisted = db.scalars(
                select(Decision).where(Decision.workspace_id == source.workspace_id)
            ).all()
            assert not any(row.statement == model_statement for row in persisted)
    finally:
        engine.dispose()


@pytest.fixture
def isolated_workspace():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        payload = create_demo(db)
        db.get(Workspace, payload["workspace"]["id"]).synthetic = False
        member = db.scalar(
            select(Person).where(
                Person.workspace_id == payload["workspace"]["id"], Person.role == "member"
            )
        )
        token = db.get(SessionToken, token_hash(payload["token"]))
        token.person_id = member.id
        db.commit()

    def dependency():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = dependency
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            client.headers["Authorization"] = "Bearer " + payload["token"]
            yield factory, payload, client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


@pytest.mark.parametrize(
    "path,body",
    [
        ("/v1/session/switch-person", "target"),
        ("/v1/session/colleague-token", "target"),
        ("/v1/people", "newadmin"),
    ],
)
def test_private_member_cannot_impersonate_mint_admin_or_create_admin(
    isolated_workspace, path, body
):
    factory, payload, client = isolated_workspace
    request = (
        {"person_id": payload["person"]["id"]}
        if body == "target"
        else {"display_name": "Unauthorized admin", "aliases": [], "role": "admin"}
    )
    response = client.post(path, json=request)
    assert response.status_code == 403, response.text
    with factory() as db:
        current_session = db.get(SessionToken, token_hash(payload["token"]))
        assert db.get(Person, current_session.person_id).role == "member"
        assert len(db.scalars(select(SessionToken)).all()) == 1
        assert db.scalar(select(Person).where(Person.display_name == "Unauthorized admin")) is None


@pytest.mark.parametrize("action", ["accept", "reject"])
def test_private_member_cannot_review_new_task_proposal_without_authority(
    isolated_workspace, action
):
    factory, payload, client = isolated_workspace
    with factory() as db:
        proposal = Proposal(
            workspace_id=payload["workspace"]["id"],
            project_id=payload["project"]["id"],
            operation="CREATE",
            title="Someone else's unconfirmed task",
            patch={"title": "Someone else's unconfirmed task"},
            evidence_ids=[],
            reason_codes=["SYNTHETIC_TEST"],
            uncertainties=[],
            status="pending",
        )
        db.add(proposal)
        db.commit()
        proposal_id = proposal.id
    response = client.post(
        f"/v1/proposals/{proposal_id}/{action}", json={} if action == "accept" else None
    )
    assert response.status_code == 403, response.text
    with factory() as db:
        assert db.get(Proposal, proposal_id).status == "pending"
        assert (
            db.scalar(select(Task).where(Task.title == "Someone else's unconfirmed task")) is None
        )


def test_context_memory_contains_prior_title_but_excludes_other_scope_removed_and_future(
    isolated_workspace,
):
    factory, payload, _ = isolated_workspace
    with factory() as db:
        other = create_demo(db)
        project = Project(workspace_id=payload["workspace"]["id"], name="Other project")
        db.add(project)
        db.flush()
        stamp = datetime(2026, 11, 29, 3, tzinfo=UTC)

        def source(label, workspace_id, project_id, occurred_at, removed=False):
            row = SourceEvent(
                workspace_id=workspace_id,
                project_id=project_id,
                provider="manual",
                external_event_id=label,
                source_object_id=label,
                revision="1",
                actor_id=None,
                occurred_at=occurred_at,
                timezone="Asia/Ho_Chi_Minh",
                text=label,
                content_hash="synthetic",
                data={"removed": removed},
            )
            db.add(row)
            db.flush()
            return row

        workspace_id, project_id = payload["workspace"]["id"], payload["project"]["id"]
        prior = source("An làm BCD", workspace_id, project_id, stamp - timedelta(hours=1))
        current = source("Sai, An làm TEF mới đúng", workspace_id, project_id, stamp)
        forbidden = [
            source(
                "Other tenant private",
                other["workspace"]["id"],
                other["project"]["id"],
                stamp - timedelta(hours=1),
            ),
            source("Other project private", workspace_id, project.id, stamp - timedelta(hours=1)),
            source("Removed text", workspace_id, project_id, stamp - timedelta(hours=1), True),
            source("Future text", workspace_id, project_id, stamp + timedelta(hours=1)),
        ]
        task = db.scalar(
            select(Task).where(Task.workspace_id == workspace_id, Task.project_id == project_id)
        )
        db.add(
            TaskEvent(
                workspace_id=workspace_id,
                task_id=task.id,
                operation="PATCH",
                prior_version=1,
                new_version=2,
                patch={"title": "An làm TEF"},
                before={"title": "An làm BCD"},
                created_at=current.received_at - timedelta(seconds=1),
                actor="manual:test",
                evidence_ids=[],
            )
        )
        db.flush()
        memory = conversation_memory(db, current, [task])
        assert prior.id in {row["id"] for row in memory["sources"]}
        assert not {row.id for row in forbidden} & {row["id"] for row in memory["sources"]}
        assert current.id not in {row["id"] for row in memory["sources"]}
        assert any(event["before"].get("title") == "An làm BCD" for event in memory["task_history"])
