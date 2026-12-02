"""Automation state transitions with isolated SQLite and fake transports, not live APIs."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app import automation
from app.auth import create_demo
from app.db import Base, ChannelRoute, IntegrationConnection, Job, SourceEvent, Workspace, uid

STAMP = datetime(2026, 11, 27, 5, 0, tzinfo=UTC)


@pytest.fixture
def store(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'automation.sqlite'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        session = create_demo(db)
        workspace = db.get(Workspace, session["workspace"]["id"])
        workspace.synthetic = False
        db.commit()
    monkeypatch.setattr(automation, "slack_client", lambda: None)
    yield factory, session
    engine.dispose()


def connection(factory, session, provider, config):
    with factory() as db:
        row = IntegrationConnection(
            workspace_id=session["workspace"]["id"],
            provider=provider,
            external_workspace_id="TTEST123" if provider == "slack" else "a" * 24,
            status="connected",
            config=config,
        )
        db.add(row)
        db.commit()
        return row.id


def slack_job(factory, session, *, opted_in=True):
    connection_id = connection(factory, session, "slack", {"notify_results": opted_in})
    with factory() as db:
        from app.db import Task

        task = db.scalar(select(Task).where(Task.workspace_id == session["workspace"]["id"]))
        source = SourceEvent(
            workspace_id=task.workspace_id,
            project_id=task.project_id,
            provider="slack",
            external_event_id=uid(),
            source_object_id="CTEST123:1795755600.000001",
            revision="1",
            text="private raw text must not echo",
            occurred_at=STAMP,
            timezone="Asia/Ho_Chi_Minh",
            content_hash="synthetic",
            channel_id="CTEST123",
            data={"slack_team_id": "TTEST123"},
        )
        db.add(source)
        db.flush()
        job = Job(
            workspace_id=task.workspace_id,
            source_event_id=source.id,
            state="succeeded",
            result={"task_ids": [task.id], "proposal_ids": []},
        )
        db.add_all(
            [
                job,
                ChannelRoute(
                    workspace_id=task.workspace_id,
                    project_id=task.project_id,
                    provider="slack",
                    external_workspace_id="TTEST123",
                    channel_id="CTEST123",
                    enabled=True,
                ),
            ]
        )
        db.commit()
        return connection_id, job.id, task.id


def test_pull_optin_minimum_interval_and_persisted_reservation(store, monkeypatch):
    factory, session = store
    row_id = connection(
        factory,
        session,
        "trello",
        {"auto_pull": True, "pull_interval_seconds": 1, "done_list_id": "d" * 24},
    )
    calls = []

    async def pull(*, context, db):
        with factory() as observer:
            row = observer.get(IntegrationConnection, row_id)
            assert row.config["last_pull_at"] == STAMP.isoformat()
        assert context["person"].role == "admin"
        calls.append(context["workspace"].id)
        return {"updated": 0}

    monkeypatch.setattr(automation.trello_routes, "pull", pull)
    assert asyncio.run(automation.run_once(factory, lambda: STAMP))["pulls"] == 1
    assert (
        asyncio.run(automation.run_once(factory, lambda: STAMP + timedelta(seconds=59)))["pulls"]
        == 0
    )
    assert len(calls) == 1


def test_pull_not_automatically_enabled_and_failure_is_bounded(store, monkeypatch):
    factory, session = store
    row_id = connection(factory, session, "trello", {"done_list_id": "d" * 24})
    calls = []

    async def fail(**kwargs):
        calls.append(1)
        raise RuntimeError("secret upstream error never returned")

    monkeypatch.setattr(automation.trello_routes, "pull", fail)
    assert asyncio.run(automation.run_once(factory, lambda: STAMP)) == {
        "pulls": 0,
        "notifications": 0,
        "errors": 0,
    }
    with factory() as db:
        row = db.get(IntegrationConnection, row_id)
        row.config = {**row.config, "auto_pull": True}
        db.commit()
    assert asyncio.run(automation.run_once(factory, lambda: STAMP))["errors"] == 1
    assert asyncio.run(automation.run_once(factory, lambda: STAMP))["errors"] == 0
    assert len(calls) == 1


def test_slack_feedback_intent_committed_and_restart_dedup(store, monkeypatch):
    factory, session = store
    _, job_id, task_id = slack_job(factory, session)
    calls = []

    class FakeSlack:
        async def call(self, method, payload):
            with factory() as observer:
                assert observer.get(Job, job_id).result["notification_status"] == "inflight"
            if method == "chat.getPermalink":
                return {
                    "ok": True,
                    "permalink": "https://synthetic.slack.com/archives/CTEST123/p1795755600000001",
                }
            assert method == "chat.postMessage"
            assert task_id in payload["text"]
            assert "private raw text" not in str(payload)
            assert payload["channel"] == "CTEST123"
            calls.append(payload)
            return {"ok": True}

    monkeypatch.setattr(automation, "slack_client", FakeSlack)
    assert asyncio.run(automation.run_once(factory, lambda: STAMP))["notifications"] == 1
    assert (
        asyncio.run(automation.run_once(factory, lambda: STAMP + timedelta(minutes=2)))[
            "notifications"
        ]
        == 0
    )
    assert len(calls) == 1
    with factory() as db:
        assert db.get(Job, job_id).result["notification_status"] == "sent"


def test_slack_unknown_outcome_no_retry(store, monkeypatch):
    factory, session = store
    _, job_id, _ = slack_job(factory, session)
    calls = []

    class FakeSlack:
        async def call(self, *args):
            calls.append(1)
            raise RuntimeError("synthetic timeout")

    monkeypatch.setattr(automation, "slack_client", FakeSlack)
    assert asyncio.run(automation.run_once(factory, lambda: STAMP))["errors"] == 1
    assert (
        asyncio.run(automation.run_once(factory, lambda: STAMP + timedelta(minutes=2)))["errors"]
        == 0
    )
    assert len(calls) == 1
    with factory() as db:
        assert db.get(Job, job_id).result["notification_status"] == "uncertain"


def test_slack_process_death_inflight_never_replayed(store, monkeypatch):
    factory, session = store
    _, job_id, _ = slack_job(factory, session)

    class Death(BaseException):
        pass

    class FakeSlack:
        async def call(self, *args):
            raise Death()

    monkeypatch.setattr(automation, "slack_client", FakeSlack)
    with pytest.raises(Death):
        asyncio.run(automation.run_once(factory, lambda: STAMP))
    assert (
        asyncio.run(automation.run_once(factory, lambda: STAMP + timedelta(minutes=2)))[
            "notifications"
        ]
        == 0
    )
    with factory() as db:
        assert db.get(Job, job_id).result["notification_status"] == "inflight"


def test_slack_notify_requires_optin_and_enabled_route(store, monkeypatch):
    factory, session = store
    connection_id, _, _ = slack_job(factory, session, opted_in=False)

    class FakeSlack:
        async def call(self, *args):
            pytest.fail("external call without opt-in/channel consent")

    monkeypatch.setattr(automation, "slack_client", FakeSlack)
    assert asyncio.run(automation.run_once(factory, lambda: STAMP))["notifications"] == 0
    with factory() as db:
        row = db.get(IntegrationConnection, connection_id)
        row.config = {"notify_results": True}
        route = db.scalar(select(ChannelRoute))
        route.enabled = False
        db.commit()
    assert asyncio.run(automation.run_once(factory, lambda: STAMP))["notifications"] == 0


def test_slack_feedback_attaches_approval_buttons_and_showcase_cooldown(store, monkeypatch):
    import json as pyjson

    from app.db import Proposal

    factory, session = store
    connection_id = connection(factory, session, "slack", {"notify_results": True})
    with factory() as db:
        ws = db.get(Workspace, session["workspace"]["id"])
        ws.kind = "showcase"
        prop = Proposal(
            workspace_id=ws.id,
            project_id=session["project"]["id"],
            operation="CREATE",
            title="Việc bí mật không echo",
            patch={"title": "Việc bí mật không echo"},
            evidence_ids=[],
            status="pending",
        )
        source = SourceEvent(
            workspace_id=ws.id,
            project_id=session["project"]["id"],
            provider="slack",
            external_event_id=uid(),
            source_object_id="CTEST123:1795755600.000010",
            revision="1",
            text="private raw text must not echo",
            occurred_at=STAMP,
            timezone="Asia/Ho_Chi_Minh",
            content_hash="synthetic",
            channel_id="CTEST123",
            data={"slack_team_id": "TTEST123"},
        )
        db.add_all([prop, source])
        db.flush()
        job1 = Job(
            workspace_id=ws.id,
            source_event_id=source.id,
            state="succeeded",
            result={"task_ids": [], "proposal_ids": [prop.id]},
        )
        source2 = SourceEvent(
            workspace_id=ws.id,
            project_id=session["project"]["id"],
            provider="slack",
            external_event_id=uid(),
            source_object_id="CTEST123:1795755600.000020",
            revision="1",
            text="private raw text 2",
            occurred_at=STAMP,
            timezone="Asia/Ho_Chi_Minh",
            content_hash="synthetic2",
            channel_id="CTEST123",
            data={"slack_team_id": "TTEST123"},
        )
        db.add(source2)
        db.flush()
        job2 = Job(
            workspace_id=ws.id,
            source_event_id=source2.id,
            state="succeeded",
            result={"task_ids": [], "proposal_ids": [prop.id]},
        )
        db.add_all(
            [
                job1,
                job2,
                ChannelRoute(
                    workspace_id=ws.id,
                    project_id=session["project"]["id"],
                    provider="slack",
                    external_workspace_id="TTEST123",
                    channel_id="CTEST123",
                    enabled=True,
                ),
            ]
        )
        db.commit()
        prop_id = prop.id

    sent_payloads = []

    class FakeSlack:
        async def call(self, method, payload):
            if method == "chat.getPermalink":
                return {
                    "ok": True,
                    "permalink": "https://synthetic.slack.com/archives/CTEST123/p1795755600000010",
                }
            sent_payloads.append(payload)
            return {"ok": True}

    monkeypatch.setattr(automation, "slack_client", FakeSlack)
    assert asyncio.run(automation.run_once(factory, lambda: STAMP))["notifications"] == 1
    elements = sent_payloads[0]["blocks"][1]["elements"]
    assert elements[0]["url"].startswith("https://synthetic.slack.com/")
    assert [el.get("action_id") for el in elements[1:]] == [
        "followthrough_accept",
        "followthrough_reject",
    ]
    assert pyjson.loads(elements[1]["value"])["proposal_id"] == prop_id
    assert "private raw text" not in str(sent_payloads[0])
    # Within 5s cooldown -> 0; at +6s -> 1 (showcase uses 5s instead of 60s).
    assert (
        asyncio.run(automation.run_once(factory, lambda: STAMP + timedelta(seconds=3)))[
            "notifications"
        ]
        == 0
    )
    assert (
        asyncio.run(automation.run_once(factory, lambda: STAMP + timedelta(seconds=6)))[
            "notifications"
        ]
        == 1
    )
    assert connection_id
