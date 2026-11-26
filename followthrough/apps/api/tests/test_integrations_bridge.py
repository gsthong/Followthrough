"""Local isolated tenant/integration authorization tests, never real provider calls."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import create_demo
from app.config import settings
from app.db import Base, Workspace, get_db
from app.integration_bridge import router as slack_routes
from app.operator_routes import router as operator_routes
from app.trello_routes import router as trello_routes


@pytest.fixture
def context():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        demo = create_demo(db)
    app = FastAPI()
    app.include_router(slack_routes)
    app.include_router(operator_routes)
    app.include_router(trello_routes)

    def override():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer " + demo["token"]
        yield client, factory, demo
    engine.dispose()


def test_public_demo_cannot_bind_slack_operator_credentials(context, monkeypatch):
    client, _, demo = context
    monkeypatch.setenv("SLACK_SIGNING_SECRET", "synthetic-only")
    monkeypatch.setenv("SLACK_BOT_TOKEN", "synthetic-only")
    response = client.post(
        "/v1/integrations/slack/connect",
        json={
            "team_id": "T123456",
            "channel_id": "C123456",
            "user_id": "U123456",
            "project_id": demo["project"]["id"],
            "consent_to_process": True,
        },
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "DEMO_EXTERNAL_ACTION_FORBIDDEN"


def test_public_demo_cannot_bind_trello_operator_credentials(context, monkeypatch):
    client, _, demo = context
    monkeypatch.setenv("TRELLO_API_KEY", "synthetic-only")
    monkeypatch.setenv("TRELLO_TOKEN", "synthetic-only")
    response = client.post(
        "/v1/integrations/trello/connect",
        json={
            "project_id": demo["project"]["id"],
            "board_id": "a" * 24,
            "list_id": "b" * 24,
            "consent_to_process": True,
            "write_authorized": True,
        },
    )
    assert response.status_code == 403


def test_operator_bootstrap_requires_explicit_strong_secret(context, monkeypatch):
    from pydantic import SecretStr

    client, _, _ = context
    monkeypatch.setattr(settings, "app_secret", SecretStr(""))
    body = {"name": "Private synthetic test", "project_name": "Project", "admin_name": "Admin"}
    assert client.post("/v1/workspaces", json=body).status_code == 403
    monkeypatch.setattr(settings, "app_secret", SecretStr("x" * 40))
    assert (
        client.post("/v1/workspaces", json=body, headers={"X-Operator-Token": "wrong"}).status_code
        == 403
    )
    response = client.post("/v1/workspaces", json=body, headers={"X-Operator-Token": "x" * 40})
    assert response.status_code == 201
    assert response.json()["synthetic"] is False
    assert response.json()["workspace"]["name"] == body["name"]


def test_private_tenant_cannot_bind_global_resources_without_operator_grant(context, monkeypatch):
    from pydantic import SecretStr

    client, factory, demo = context
    with factory() as db:
        workspace = db.get(Workspace, demo["workspace"]["id"])
        workspace.synthetic = False
        db.commit()
    monkeypatch.setattr(settings, "app_secret", SecretStr("x" * 40))
    response = client.post(
        "/v1/integrations/trello/connect",
        json={
            "project_id": demo["project"]["id"],
            "board_id": "a" * 24,
            "list_id": "b" * 24,
            "consent_to_process": True,
        },
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "OPERATOR_RESOURCE_GRANT_REQUIRED"


def test_operator_bootstrap_bad_timezone_controlled(context, monkeypatch):
    from pydantic import SecretStr

    client, _, _ = context
    monkeypatch.setattr(settings, "app_secret", SecretStr("x" * 40))
    response = client.post(
        "/v1/workspaces",
        json={
            "name": "Private",
            "project_name": "P",
            "admin_name": "A",
            "timezone": "Invalid/Zone",
        },
        headers={"X-Operator-Token": "x" * 40},
    )
    assert response.status_code == 422
