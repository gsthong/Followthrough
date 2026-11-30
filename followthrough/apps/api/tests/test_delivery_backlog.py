"""Messenger result-delivery regressions (SQLite, fake clients; never live platform proof)."""

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import discord_bot, telegram_bot
from app.auth import create_demo
from app.db import Base, ChannelRoute, IntegrationConnection, Job, SourceEvent, now, uid

CHANNEL = {"discord": "234567", "telegram": "-1001234567"}
KEY = {"discord": "discord_delivery", "telegram": "telegram_delivery"}


@pytest.fixture
def store(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'delivery.sqlite'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        session = create_demo(db)
        workspace, project = session["workspace"]["id"], session["project"]["id"]
        for provider, channel in CHANNEL.items():
            db.add_all(
                [
                    IntegrationConnection(
                        workspace_id=workspace,
                        provider=provider,
                        external_workspace_id="123456" if provider == "discord" else channel,
                        status="connected",
                        config={},
                    ),
                    ChannelRoute(
                        workspace_id=workspace,
                        project_id=project,
                        provider=provider,
                        external_workspace_id="123456" if provider == "discord" else channel,
                        channel_id=channel,
                        enabled=True,
                    ),
                ]
            )
        db.commit()
    yield factory, workspace, project
    engine.dispose()


def add_job(factory, workspace, project, provider, *, result, age_minutes):
    with factory() as db:
        source = SourceEvent(
            workspace_id=workspace,
            project_id=project,
            provider=provider,
            external_event_id=uid(),
            source_object_id=uid(),
            revision="1",
            occurred_at=now(),
            timezone="UTC",
            text="synthetic",
            content_hash=uid(),
            channel_id=CHANNEL[provider],
        )
        db.add(source)
        db.flush()
        job = Job(
            workspace_id=workspace,
            source_event_id=source.id,
            state="succeeded",
            result=result,
            next_run=now() - timedelta(minutes=age_minutes),
        )
        db.add(job)
        db.commit()
        return job.id


class FakeClient:
    def __init__(self):
        self.calls = 0

    async def send_message(self, *args, **kwargs):
        self.calls += 1


SENDERS = {"discord": discord_bot.send_results, "telegram": telegram_bot.send_results}


@pytest.mark.parametrize("provider", ["discord", "telegram"])
def test_new_result_delivered_despite_backlog_of_delivered_jobs(store, provider):
    factory, workspace, project = store
    for index in range(101):
        add_job(
            factory,
            workspace,
            project,
            provider,
            result={KEY[provider]: "sent"},
            age_minutes=1000 - index,
        )
    fresh = add_job(factory, workspace, project, provider, result={}, age_minutes=0)
    client = FakeClient()
    assert asyncio.run(SENDERS[provider](client, factory)) is True
    assert client.calls == 1
    with factory() as db:
        assert db.get(Job, fresh).result[KEY[provider]] == "sent"


@pytest.mark.parametrize("provider", ["discord", "telegram"])
def test_stale_inflight_claim_becomes_uncertain_and_is_not_resent(store, provider):
    factory, workspace, project = store
    key = KEY[provider]
    stale = add_job(
        factory,
        workspace,
        project,
        provider,
        result={key: "inflight", key + "_claimed_at": (now() - timedelta(minutes=10)).isoformat()},
        age_minutes=20,
    )
    fresh = add_job(
        factory,
        workspace,
        project,
        provider,
        result={key: "inflight", key + "_claimed_at": (now() - timedelta(minutes=1)).isoformat()},
        age_minutes=10,
    )
    client = FakeClient()
    assert asyncio.run(SENDERS[provider](client, factory)) is False
    assert client.calls == 0
    with factory() as db:
        assert db.get(Job, stale).result[key] == "uncertain"
        assert db.get(Job, fresh).result[key] == "inflight"
