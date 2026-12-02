"""Showcase Slack channel: anyone posting in the enabled channel becomes a plain member.

Synthetic SQLite only; Slack Web API calls are replaced, never reached.
"""

import asyncio
import json

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.db import (
    Base,
    ChannelRoute,
    ExternalIdentity,
    IntegrationConnection,
    Person,
    Project,
    Proposal,
    Workspace,
    get_db,
)
from app.integration_bridge import SlackBridge
from app.integration_bridge import router as slack_routes
from app.operator_routes import router as operator_routes

TEAM = "TSHOWCASE1"
CHANNEL = "CSHOWCASE1"
STRANGER = "USTRANGER1"
SECRET = "x" * 40


def slack_user(name="Minh", team=TEAM, **extra):
    async def fake(method, params=None):
        assert method == "users.info"
        return {
            "ok": True,
            "user": {"id": params["user"], "team_id": team, "profile": {"display_name": name}}
            | extra,
        }

    return fake


@pytest.fixture
def showcase(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        workspace = Workspace(name="Showcase", synthetic=False, kind="showcase")
        db.add(workspace)
        db.flush()
        project = Project(workspace_id=workspace.id, name="Slack #test")
        admin = Person(workspace_id=workspace.id, display_name="Lan", aliases=["Lan"], role="admin")
        db.add_all([project, admin])
        db.flush()
        db.add_all(
            [
                IntegrationConnection(
                    workspace_id=workspace.id,
                    provider="slack",
                    external_workspace_id=TEAM,
                    status="connected",
                    config={"bot_user_id": "UBOTSHOW1", "auto_enroll": True},
                ),
                ChannelRoute(
                    workspace_id=workspace.id,
                    project_id=project.id,
                    provider="slack",
                    external_workspace_id=TEAM,
                    channel_id=CHANNEL,
                    enabled=True,
                ),
            ]
        )
        db.commit()
        ids = {"workspace": workspace.id, "project": project.id, "admin": admin.id}
    monkeypatch.setattr("app.integration_bridge.SessionLocal", factory)
    yield factory, ids
    engine.dispose()


def people(factory, ids):
    with factory() as db:
        return db.scalars(select(Person).where(Person.workspace_id == ids["workspace"])).all()


def test_channel_poster_is_enrolled_as_plain_member_once(showcase, monkeypatch):
    factory, ids = showcase
    monkeypatch.setattr("app.integration_bridge.slack_get", slack_user("Minh"))
    bridge = SlackBridge()
    first = asyncio.run(bridge.slack_context(TEAM, CHANNEL, STRANGER))
    second = asyncio.run(bridge.slack_context(TEAM, CHANNEL, STRANGER))
    assert first and second and first["person_id"] == second["person_id"]
    assert first["is_admin"] is False and first["project_id"] == ids["project"]
    minh = [person for person in people(factory, ids) if person.display_name == "Minh"]
    assert len(minh) == 1 and minh[0].role == "member"
    with factory() as db:
        identity = db.scalar(
            select(ExternalIdentity).where(ExternalIdentity.external_user_id == STRANGER)
        )
        assert identity.verified and identity.person_id == minh[0].id


def test_slack_name_matching_admin_never_borrows_admin(showcase, monkeypatch):
    factory, ids = showcase
    monkeypatch.setattr("app.integration_bridge.slack_get", slack_user("lan"))
    context = asyncio.run(SlackBridge().slack_context(TEAM, CHANNEL, STRANGER))
    assert context["person_id"] != ids["admin"] and context["is_admin"] is False
    names = sorted(person.display_name for person in people(factory, ids))
    assert names == ["Lan", "lan (Slack)"]


def test_no_enrollment_without_flag_disabled_channel_other_team_or_bot(showcase, monkeypatch):
    factory, ids = showcase
    bridge = SlackBridge()
    monkeypatch.setattr("app.integration_bridge.slack_get", slack_user("Minh"))
    assert asyncio.run(bridge.slack_context(TEAM, "COTHERCH1", STRANGER)) is None
    monkeypatch.setattr("app.integration_bridge.slack_get", slack_user("Minh", team="TOTHER111"))
    assert asyncio.run(bridge.slack_context(TEAM, CHANNEL, STRANGER)) is None
    monkeypatch.setattr("app.integration_bridge.slack_get", slack_user("Bot", is_bot=True))
    assert asyncio.run(bridge.slack_context(TEAM, CHANNEL, STRANGER)) is None
    with factory() as db:
        connection = db.scalar(select(IntegrationConnection))
        connection.config = {"bot_user_id": "UBOTSHOW1"}
        db.commit()
    monkeypatch.setattr("app.integration_bridge.slack_get", slack_user("Minh"))
    assert asyncio.run(bridge.slack_context(TEAM, CHANNEL, STRANGER)) is None
    assert [person.display_name for person in people(factory, ids)] == ["Lan"]


def test_slack_lookup_failure_ignores_message(showcase, monkeypatch):
    factory, ids = showcase

    async def down(method, params=None):
        raise HTTPException(503, "SLACK_VERIFY_FAILED")

    monkeypatch.setattr("app.integration_bridge.slack_get", down)
    assert asyncio.run(SlackBridge().slack_context(TEAM, CHANNEL, STRANGER)) is None
    assert len(people(factory, ids)) == 1


def pending_create(factory, ids):
    with factory() as db:
        row = Proposal(
            workspace_id=ids["workspace"],
            project_id=ids["project"],
            operation="CREATE",
            patch={"title": "Checklist demo"},
            evidence_ids=[],
            title="Checklist demo",
            reason_codes=["MODEL_PROPOSAL"],
            uncertainties=[],
        )
        db.add(row)
        db.commit()
        return row.id


@pytest.mark.parametrize("kind,allowed", [("showcase", True), ("operator", False)])
def test_slack_member_may_confirm_new_task_only_in_showcase(showcase, monkeypatch, kind, allowed):
    factory, ids = showcase
    monkeypatch.setattr("app.integration_bridge.slack_get", slack_user("Minh"))
    bridge = SlackBridge()
    context = asyncio.run(bridge.slack_context(TEAM, CHANNEL, STRANGER))
    with factory() as db:
        db.get(Workspace, ids["workspace"]).kind = kind
        db.commit()
    proposal_id = pending_create(factory, ids)
    with pytest.raises(HTTPException) as refused:
        asyncio.run(
            bridge.slack_action(
                context, "followthrough_accept", json.dumps({"proposal_id": proposal_id})
            )
        )
    # Authority passes in the showcase; evidence rules still apply afterwards.
    assert refused.value.detail == ("EVIDENCE_REQUIRED" if allowed else "REVIEW_AUTHORITY_REQUIRED")


@pytest.fixture
def operator_client(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(settings, "app_secret", settings.app_secret.__class__(SECRET))
    app = FastAPI()
    app.include_router(slack_routes)
    app.include_router(operator_routes)

    def override():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override
    with TestClient(app) as client:
        client.headers["X-Operator-Token"] = SECRET
        yield client
    engine.dispose()


def create(client, kind):
    response = client.post(
        "/v1/workspaces",
        json={"name": "Showcase", "project_name": "Slack #test", "admin_name": "Lan", "kind": kind},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_operator_creates_showcase_and_only_showcase_may_auto_enroll(operator_client, monkeypatch):
    showcase = create(operator_client, "showcase")
    assert showcase["kind"] == "showcase"
    plain = create(operator_client, "operator")
    monkeypatch.setenv("SLACK_BOT_TOKEN", "synthetic-only")
    monkeypatch.setenv("SLACK_APP_TOKEN", "synthetic-only")
    response = operator_client.post(
        "/v1/integrations/slack/connect",
        json={
            "team_id": TEAM,
            "channel_id": CHANNEL,
            "user_id": "UOWNER1111",
            "project_id": plain["project"]["id"],
            "consent_to_process": True,
            "auto_enroll": True,
        },
        headers={"Authorization": "Bearer " + plain["token"]},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "AUTO_ENROLL_SHOWCASE_ONLY"


def test_showcase_member_may_review_patch_not_cancel_and_invite_lasts_30_days(showcase, monkeypatch):
    from datetime import timedelta

    from app.db import Evidence, SourceEvent, Task, now
    from app.invites import aware, issue_invite

    factory, ids = showcase
    monkeypatch.setattr("app.integration_bridge.slack_get", slack_user("Minh"))
    bridge = SlackBridge()
    context = asyncio.run(bridge.slack_context(TEAM, CHANNEL, STRANGER))
    with factory() as db:
        admin = db.scalar(select(Person).where(Person.workspace_id == ids["workspace"], Person.role == "admin"))
        ws = db.get(Workspace, ids["workspace"])
        invite, _ = issue_invite(db, ws, admin)
        assert aware(invite.expires_at) > now() + timedelta(days=29)
        source = SourceEvent(
            workspace_id=ids["workspace"],
            project_id=ids["project"],
            provider="slack",
            external_event_id="ev-patch",
            source_object_id="C:1",
            revision="1",
            actor_id=admin.id,
            occurred_at=now(),
            timezone="Asia/Ho_Chi_Minh",
            text="Dời hạn sang 08/12 nhé",
            content_hash="x",
            data={},
        )
        db.add(source)
        db.flush()
        ev = Evidence(
            workspace_id=ids["workspace"],
            source_event_id=source.id,
            quote=source.text,
            char_start=0,
            char_end=len(source.text),
        )
        db.add(ev)
        task = Task(
            workspace_id=ids["workspace"],
            project_id=ids["project"],
            title="Việc của Lan",
            owner_id=admin.id,
        )
        db.add(task)
        db.flush()
        patch_prop = Proposal(
            workspace_id=ids["workspace"],
            project_id=ids["project"],
            operation="PATCH",
            target_id=task.id,
            expected_version=1,
            patch={"due_date": "2026-12-08"},
            evidence_ids=[ev.id],
            title="Việc của Lan",
            reason_codes=["MODEL_PROPOSAL"],
            uncertainties=[],
        )
        cancel_prop = Proposal(
            workspace_id=ids["workspace"],
            project_id=ids["project"],
            operation="CANCEL",
            target_id=task.id,
            expected_version=2,
            patch={"status": "cancelled"},
            evidence_ids=[ev.id],
            title="Việc của Lan",
            reason_codes=["DESTRUCTIVE"],
            uncertainties=[],
        )
        db.add_all([patch_prop, cancel_prop])
        db.commit()
        patch_id, cancel_id, task_id = patch_prop.id, cancel_prop.id, task.id
    res = asyncio.run(
        bridge.slack_action(
            context,
            "followthrough_accept",
            json.dumps({"proposal_id": patch_id, "expected_version": 1}),
        )
    )
    assert res["status"] == "accepted" and res["task_id"] == task_id
    with factory() as db:
        assert db.get(Task, task_id).due_date == "2026-12-08"
    with pytest.raises(HTTPException) as denied:
        asyncio.run(
            bridge.slack_action(
                context,
                "followthrough_accept",
                json.dumps({"proposal_id": cancel_id, "expected_version": 2}),
            )
        )
    assert denied.value.status_code == 403 and denied.value.detail == "REVIEW_AUTHORITY_REQUIRED"
