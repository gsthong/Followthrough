"""Offline release regressions; SQLite verifies durable intent, not PostgreSQL locks."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

from followthrough_connectors.discord import normalize_gateway_event
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth import create_demo
from app.db import Base, ChannelRoute, IntegrationConnection, Job, SourceEvent, now, uid
from app.discord_bot import normalize_sdk_message, send_results


def test_feedback_claim_committed_before_send_and_second_worker_skips(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'discord-release.sqlite'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        session = create_demo(db)
        workspace, project = session["workspace"]["id"], session["project"]["id"]
        source = SourceEvent(
            workspace_id=workspace,
            project_id=project,
            provider="discord",
            external_event_id=uid(),
            source_object_id="234567:456789",
            revision="1",
            occurred_at=now(),
            timezone="UTC",
            text="synthetic",
            content_hash="synthetic",
            channel_id="234567",
        )
        db.add(source)
        db.flush()
        job = Job(workspace_id=workspace, source_event_id=source.id, state="succeeded", result={})
        db.add_all(
            [
                job,
                IntegrationConnection(
                    workspace_id=workspace,
                    provider="discord",
                    external_workspace_id="123456",
                    status="connected",
                    config={},
                ),
                ChannelRoute(
                    workspace_id=workspace,
                    project_id=project,
                    provider="discord",
                    external_workspace_id="123456",
                    channel_id="234567",
                    enabled=True,
                ),
            ]
        )
        db.commit()
        job_id = job.id

    class Fake:
        calls = 0

        async def send_message(self, channel, content, *, nonce, components=None):
            self.calls += 1
            assert nonce == job_id.replace("-", "")[:25]
            with factory() as observer:
                assert observer.get(Job, job_id).result["discord_delivery"] == "inflight"
            assert await send_results(self, factory) is False

    fake = Fake()
    assert asyncio.run(send_results(fake, factory)) is True
    assert asyncio.run(send_results(fake, factory)) is False
    assert fake.calls == 1
    with factory() as db:
        assert db.get(Job, job_id).result["discord_delivery"] == "sent"
    engine.dispose()


def test_sdk_forward_reference_and_snapshot_provenance_preserved():
    message = SimpleNamespace(
        id=323456789012345678,
        guild=SimpleNamespace(id=123456789012345678),
        channel=SimpleNamespace(id=223456789012345678),
        author=SimpleNamespace(id=423456789012345678, bot=False),
        content="Forwarded commitment",
        created_at=datetime(2026, 11, 30, tzinfo=UTC),
        webhook_id=None,
        reference=SimpleNamespace(type=SimpleNamespace(value=1), message_id=523456789012345678),
        message_snapshots=[],
    )
    event = normalize_gateway_event(normalize_sdk_message(message))
    assert event["metadata"]["ownership_uncertain"] is True
    message.reference = None
    message.message_snapshots = [SimpleNamespace(content="private snapshot should not serialize")]
    payload = normalize_sdk_message(message)
    assert "private snapshot" not in str(payload)
    assert normalize_gateway_event(payload)["metadata"]["forwarded"] is True
    message.webhook_id = 623456789012345678
    assert normalize_gateway_event(normalize_sdk_message(message)) is None
