"""Review fixes: strangers in a no-login team workspace cannot borrow authority or run fixtures."""

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.db import Base, Person, Proposal, SourceEvent, Task, get_db
from app.engine import review_authority
from app.invites import clean_name, create_public_workspace, join_workspace
from app.main import app as main_app


@pytest.fixture
def factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def client(factory):
    def override():
        with factory() as session:
            yield session

    main_app.dependency_overrides[get_db] = override
    try:
        with TestClient(main_app, client=("10.1.2.3", 5)) as test_client:
            yield test_client
    finally:
        main_app.dependency_overrides.pop(get_db, None)


def bearer(token):
    return {"Authorization": "Bearer " + token}


def team(factory):
    with factory() as db:
        admin = create_public_workspace(db, "Nhóm", "Lan")
        member = join_workspace(db, admin["invite"]["code"], "Minh")
    return admin, member


def test_names_are_unicode_normalized_and_invisible_chars_removed(factory):
    nfd = "Bảo"  # "Bảo" typed with a combining hook above
    assert clean_name(nfd) == "Bảo"
    assert clean_name("Lan​") == "Lan"
    with factory() as db:
        created = create_public_workspace(db, "Nhóm", "Bảo")
        with pytest.raises(HTTPException) as taken:
            join_workspace(db, created["invite"]["code"], nfd)
        assert taken.value.detail == "NAME_TAKEN"
        with pytest.raises(HTTPException) as hidden:
            join_workspace(db, created["invite"]["code"], "Bảo‍")
        assert hidden.value.detail == "NAME_TAKEN"


def test_fixture_input_and_scenarios_refused_in_team_workspace(factory, client, monkeypatch):
    from app.fixtures import scenarios

    admin, _ = team(factory)
    step = scenarios()[0]["steps"][0]
    response = client.post(
        "/v1/ingest/text",
        json={
            "project_id": admin["project"]["id"],
            "text": step["text"],
            "occurred_at": step["occurred_at"],
            "timezone": "Asia/Ho_Chi_Minh",
            "source_type": "manual",
            "consent_to_process": True,
            "fixture_mode": True,
        },
        headers=bearer(admin["token"]),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "FIXTURE_INPUT_NOT_ALLOWED"
    listed = client.get("/v1/demo/scenarios", headers=bearer(admin["token"]))
    assert listed.status_code == 403


def test_member_cannot_borrow_admin_authority_via_actor_id(factory, client, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", settings.llm_api_key.__class__("x"))
    monkeypatch.setattr(settings, "llm_base_url", "http://127.0.0.1:9/v1")
    monkeypatch.setattr(settings, "llm_model", "test")
    admin, member = team(factory)
    queued = client.post(
        "/v1/ingest/text",
        json={
            "project_id": admin["project"]["id"],
            "text": "Lan: Lan làm báo cáo trước 05/12/2026.",
            "actor_id": admin["person"]["id"],
            "occurred_at": "2026-12-02T03:00:00Z",
            "timezone": "Asia/Ho_Chi_Minh",
            "source_type": "manual",
            "consent_to_process": True,
        },
        headers=bearer(member["token"]),
    )
    assert queued.status_code == 202, queued.text
    with factory() as db:
        source = db.get(SourceEvent, queued.json()["source_event_id"])
        assert source.actor_id == admin["person"]["id"]
        assert source.data["submitted_by"] == member["person"]["id"]
        speaker = db.get(Person, source.actor_id)
        authority = review_authority(db, source, speaker)
        assert authority.id == member["person"]["id"] and authority.role == "member"


def proposal(db, admin, operation, **extra):
    row = Proposal(
        workspace_id=admin["workspace"]["id"],
        project_id=admin["project"]["id"],
        operation=operation,
        patch=extra.pop("patch", {"title": "Viết kịch bản demo"}),
        evidence_ids=[],
        title="Viết kịch bản demo",
        reason_codes=["MODEL_PROPOSAL"],
        uncertainties=[],
        **extra,
    )
    db.add(row)
    db.commit()
    return row.id


def test_member_can_review_create_in_team_workspace_but_not_others_tasks(factory, client):
    admin, member = team(factory)
    with factory() as db:
        create_id = proposal(db, admin, "CREATE")
        other_id = proposal(db, admin, "CREATE")
        task = Task(
            workspace_id=admin["workspace"]["id"],
            project_id=admin["project"]["id"],
            title="Việc của Lan",
            owner_id=admin["person"]["id"],
        )
        db.add(task)
        db.commit()
        patch_id = proposal(
            db,
            admin,
            "PATCH",
            patch={"due_date": "2026-12-09"},
            target_id=task.id,
            expected_version=1,
        )
    # Authority passes for a new task (evidence rules still apply afterwards).
    accepted = client.post(
        f"/v1/proposals/{create_id}/accept", json={}, headers=bearer(member["token"])
    )
    assert accepted.status_code != 403 and accepted.json()["error"]["code"] == "EVIDENCE_REQUIRED"
    rejected = client.post(f"/v1/proposals/{other_id}/reject", headers=bearer(member["token"]))
    assert rejected.status_code == 200, rejected.text
    denied = client.post(
        f"/v1/proposals/{patch_id}/accept", json={}, headers=bearer(member["token"])
    )
    assert denied.status_code == 403


def test_team_admin_cannot_mint_sessions_for_members(factory, client):
    admin, member = team(factory)
    minted = client.post(
        "/v1/session/colleague-token",
        json={"person_id": member["person"]["id"]},
        headers=bearer(admin["token"]),
    )
    assert minted.status_code == 403


def test_member_cannot_change_settings_or_create_project(factory, client):
    _, member = team(factory)
    denied_settings = client.patch(
        "/v1/settings",
        json={"automation_policy": "proactive"},
        headers=bearer(member["token"]),
    )
    assert denied_settings.status_code == 403
    assert denied_settings.json()["error"]["code"] == "ADMIN_REQUIRED"
    denied_project = client.post(
        "/v1/projects",
        json={"name": "Dự án trái phép"},
        headers=bearer(member["token"]),
    )
    assert denied_project.status_code == 403
    assert denied_project.json()["error"]["code"] == "ADMIN_REQUIRED"


def test_rotating_personal_code_revokes_other_device_sessions(factory, client):
    admin, _ = team(factory)
    device2 = client.post("/v1/rejoin", json={"personal_code": admin["personal_code"]})
    assert device2.status_code == 201
    token2 = device2.json()["token"]
    rotated = client.post("/v1/session/personal-code", headers=bearer(admin["token"]))
    assert rotated.status_code == 201
    assert client.get("/v1/session", headers=bearer(admin["token"])).status_code == 200
    assert client.get("/v1/session", headers=bearer(token2)).status_code == 401
