import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.db import Base, get_db
from app.main import PUBLIC_WORKSPACES_PER_IP_PER_DAY, Guard
from app.main import app as main_app


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    main_app.dependency_overrides[get_db] = override
    try:
        with TestClient(main_app, client=("10.9.8.7", 50000)) as test_client:
            middleware = main_app.middleware_stack
            while middleware is not None:
                if isinstance(middleware, Guard):
                    middleware.requests.clear()
                    middleware.daily.clear()
                middleware = getattr(middleware, "app", None)
            yield test_client
    finally:
        main_app.dependency_overrides.pop(get_db, None)


def bearer(token):
    return {"Authorization": "Bearer " + token}


def create(client, name="Lan"):
    response = client.post(
        "/v1/workspaces/public", json={"workspace_name": "Nhóm giám khảo", "display_name": name}
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_public_routes_roundtrip(client):
    created = create(client)
    invite = client.get("/v1/workspaces/current/invite", headers=bearer(created["token"]))
    assert invite.status_code == 200
    assert invite.json()["code"] == created["invite"]["code"] and invite.json()["can_rotate"]
    joined = client.post(
        "/v1/join", json={"code": created["invite"]["code"], "display_name": "Minh"}
    )
    assert joined.status_code == 201
    body = joined.json()
    assert body["person"]["id"] != created["person"]["id"] and body["kind"] == "public_trial"
    member_invite = client.get("/v1/workspaces/current/invite", headers=bearer(body["token"]))
    assert member_invite.json()["code"] == created["invite"]["code"]
    assert member_invite.json()["can_rotate"] is False
    back = client.post("/v1/rejoin", json={"personal_code": body["personal_code"]})
    assert back.status_code == 201 and back.json()["person"]["id"] == body["person"]["id"]
    wrong = client.post("/v1/join", json={"code": "ZZZZ-ZZZZ", "display_name": "Ai"})
    assert wrong.status_code == 404 and wrong.json()["error"]["code"] == "INVITE_INVALID"
    taken = client.post(
        "/v1/join", json={"code": created["invite"]["code"], "display_name": "minh"}
    )
    assert taken.status_code == 409 and taken.json()["error"]["code"] == "NAME_TAKEN"


def test_new_personal_code_invalidates_old(client):
    created = create(client)
    fresh = client.post("/v1/session/personal-code", headers=bearer(created["token"]))
    assert fresh.status_code == 201 and fresh.json()["personal_code"] != created["personal_code"]
    old = client.post("/v1/rejoin", json={"personal_code": created["personal_code"]})
    assert old.status_code == 404
    new = client.post("/v1/rejoin", json={"personal_code": fresh.json()["personal_code"]})
    assert new.status_code == 201


def test_public_trial_blocks_switch_and_reset(client):
    created = create(client)
    joined = client.post(
        "/v1/join", json={"code": created["invite"]["code"], "display_name": "Minh"}
    ).json()
    switch = client.post(
        "/v1/session/switch-person",
        json={"person_id": joined["person"]["id"]},
        headers=bearer(created["token"]),
    )
    assert switch.status_code == 403
    reset = client.post(
        f"/v1/workspaces/{created['workspace']['id']}/demo/reset", headers=bearer(created["token"])
    )
    assert reset.status_code == 403


def test_demo_has_no_invite_or_personal_code(client):
    demo = client.post("/v1/sessions/demo", json={})
    assert demo.status_code == 201
    token = demo.json()["token"]
    assert client.get("/v1/workspaces/current/invite", headers=bearer(token)).status_code == 403
    assert client.post("/v1/session/personal-code", headers=bearer(token)).status_code == 403


def test_public_trial_cannot_connect_trello(client):
    created = create(client)
    response = client.post(
        "/v1/integrations/trello/connect",
        json={
            "project_id": created["project"]["id"],
            "board_id": "a" * 24,
            "list_id": "b" * 24,
            "write_authorized": True,
            "consent_to_process": True,
        },
        headers=bearer(created["token"]),
    )
    assert response.status_code == 403


def test_rotate_admin_only(client):
    created = create(client)
    joined = client.post(
        "/v1/join", json={"code": created["invite"]["code"], "display_name": "Minh"}
    ).json()
    denied = client.post("/v1/workspaces/current/invite/rotate", headers=bearer(joined["token"]))
    assert denied.status_code == 403
    rotated = client.post("/v1/workspaces/current/invite/rotate", headers=bearer(created["token"]))
    assert rotated.status_code == 201 and rotated.json()["code"] != created["invite"]["code"]
    stale = client.post("/v1/join", json={"code": created["invite"]["code"], "display_name": "Hà"})
    assert stale.status_code == 404


def test_public_create_join_rejoin_rate_limited(monkeypatch):
    monkeypatch.setattr(settings, "demo_sessions_per_minute", 3)
    inner = FastAPI()

    @inner.post("/v1/workspaces/public", status_code=201)
    @inner.post("/v1/join", status_code=201)
    @inner.post("/v1/rejoin", status_code=201)
    def ok():
        return {}

    with TestClient(Guard(inner)) as test_client:
        for path in ["/v1/workspaces/public", "/v1/join", "/v1/rejoin"]:
            codes = [test_client.post(path, json={}).status_code for _ in range(4)]
            assert codes[:3] == [201, 201, 201] and codes[3] == 429, (path, codes)
            monkeypatch.setattr(settings, "demo_sessions_per_minute", 3)
            test_client.app.requests.clear()


def test_public_create_daily_cap(monkeypatch):
    monkeypatch.setattr(settings, "demo_sessions_per_minute", 100)
    inner = FastAPI()

    @inner.post("/v1/workspaces/public", status_code=201)
    def ok():
        return {}

    guard = Guard(inner)
    with TestClient(guard) as test_client:
        codes = [
            test_client.post("/v1/workspaces/public", json={}).status_code
            for _ in range(PUBLIC_WORKSPACES_PER_IP_PER_DAY + 1)
        ]
    assert codes.count(201) == PUBLIC_WORKSPACES_PER_IP_PER_DAY == 60 and codes[-1] == 429


def test_public_trial_member_cannot_mint_colleague_token(client):
    created = create(client)
    joined = client.post(
        "/v1/join", json={"code": created["invite"]["code"], "display_name": "Minh"}
    ).json()
    minted = client.post(
        "/v1/session/colleague-token",
        json={"person_id": created["person"]["id"]},
        headers=bearer(joined["token"]),
    )
    assert minted.status_code == 403


def test_limits_key_on_forwarded_client_only_from_loopback(monkeypatch):
    monkeypatch.setattr(settings, "demo_sessions_per_minute", 2)
    inner = FastAPI()

    @inner.post("/v1/workspaces/public", status_code=201)
    def ok():
        return {}

    guard = Guard(inner)
    with TestClient(guard, client=("127.0.0.1", 1)) as local:
        for ip in ["203.0.113.5", "203.0.113.6"]:
            codes = [
                local.post(
                    "/v1/workspaces/public", json={}, headers={"X-FT-Client-IP": ip}
                ).status_code
                for _ in range(3)
            ]
            assert codes == [201, 201, 429], (ip, codes)
    guard.requests.clear()
    with TestClient(guard, client=("198.51.100.9", 1)) as remote:
        codes = [
            remote.post(
                "/v1/workspaces/public", json={}, headers={"X-FT-Client-IP": f"203.0.113.{n}"}
            ).status_code
            for n in range(3)
        ]
    assert codes == [201, 201, 429]
