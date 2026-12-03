"""Fake Discord delivery + real shared canonical DB/worker; never live Discord proof."""

import asyncio

import pytest
from pydantic import SecretStr
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth import create_demo
from app.config import settings
from app.db import (
    Base,
    ChannelRoute,
    ExternalIdentity,
    IntegrationConnection,
    Job,
    SourceEvent,
    Task,
    Workspace,
)
from app.discord_bot import ingest_event, send_results
from app.schemas import Candidate, Extraction, GroundedQuote
from app.worker import run_once


@pytest.fixture
def store(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        s = create_demo(db)
        w = db.get(Workspace, s["workspace"]["id"])
        w.synthetic = False
        db.add(
            IntegrationConnection(
                workspace_id=w.id,
                provider="discord",
                external_workspace_id="123456",
                status="connected",
                config={},
            )
        )
        db.add(
            ChannelRoute(
                workspace_id=w.id,
                project_id=s["project"]["id"],
                provider="discord",
                external_workspace_id="123456",
                channel_id="234567",
                enabled=True,
            )
        )
        db.add(
            ExternalIdentity(
                workspace_id=w.id,
                person_id=s["person"]["id"],
                provider="discord",
                external_workspace_id="123456",
                external_user_id="345678",
                verified=True,
            )
        )
        db.commit()
    monkeypatch.setattr(settings, "llm_base_url", "https://provider.invalid/v1")
    monkeypatch.setattr(settings, "llm_model", "fake")
    monkeypatch.setattr(settings, "llm_api_key", SecretStr("synthetic-only"))
    yield factory, s
    engine.dispose()


def event(**overrides):
    return {
        "event_id": "MESSAGE_CREATE:1",
        "source_object_id": "234567:456789",
        "revision": "2026-11-29T12:00:00Z",
        "guild_id": "123456",
        "channel_id": "234567",
        "user_id": "345678",
        "text": "Mình nhận làm báo cáo Discord.",
        "occurred_at": "2026-11-29T12:00:00Z",
        "kind": "message",
        "metadata": {},
        **overrides,
    }


def extractor(db, source):
    return Extraction(
        items=[
            Candidate(
                operation="CREATE",
                title="Báo cáo Discord",
                owner_ref=source.actor_id,
                acceptance_state="explicit",
                evidence=[
                    GroundedQuote(
                        source_event_id=source.id, quote=source.text, start=0, end=len(source.text)
                    )
                ],
            )
        ]
    )


class FakeClient:
    def __init__(self):
        self.messages = []

    async def send_message(self, channel, content, **kwargs):
        self.messages.append((channel, content))
        return {"id": "synthetic"}


def test_enrolled_message_shared_worker_feedback_and_retry(store):
    factory, s = store
    queued = ingest_event(event(), factory)
    assert run_once(factory, extractor=extractor)
    again = ingest_event(event(), factory)
    assert queued["source_event_id"] == again["source_event_id"]
    client = FakeClient()
    assert asyncio.run(send_results(client, factory))
    assert not asyncio.run(send_results(client, factory))
    with factory() as db:
        task = db.scalar(select(Task).where(Task.title == "Báo cáo Discord"))
        assert task.workspace_id == s["workspace"]["id"]
    assert task.id in client.messages[0][1]


def test_unmapped_user_and_partial_edit_never_extract(store):
    factory, _ = store
    assert (
        ingest_event(event(user_id="999999"), factory)["reason"] == "CHANNEL_OR_USER_NOT_ENROLLED"
    )
    assert (
        ingest_event(
            event(kind="message_partial", text=None, metadata={"requires_read": True}), factory
        )["reason"]
        == "PARTIAL_EDIT_NEEDS_CONTEXT"
    )


def test_delete_without_actor_scrubs_known_channel_source(store):
    factory, _ = store
    queued = ingest_event(event(), factory)
    result = ingest_event(
        event(
            event_id="MESSAGE_DELETE:1",
            kind="message_deleted",
            user_id=None,
            text="",
            occurred_at=None,
        ),
        factory,
    )
    assert result["removed"] == 1
    with factory() as db:
        source = db.get(SourceEvent, queued["source_event_id"])
        assert source.text == "" and source.data["removed"]
        assert db.get(Job, queued["job_id"]).state == "failed"
