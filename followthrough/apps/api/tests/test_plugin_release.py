"""Offline release boundary regressions; no platform credentials or network."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.delivery import expire_stale_claims


def test_telegram_intent_committed_before_await_second_sender_skips(tmp_path):
    import asyncio

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.auth import create_demo
    from app.db import Base, ChannelRoute, IntegrationConnection, Job, SourceEvent, now, uid
    from app.telegram_bot import send_results

    engine = create_engine(f"sqlite:///{tmp_path / 'telegram-claim.sqlite'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        session = create_demo(db)
        workspace, project = session["workspace"]["id"], session["project"]["id"]
        source = SourceEvent(
            workspace_id=workspace,
            project_id=project,
            provider="telegram",
            external_event_id=uid(),
            source_object_id=uid(),
            occurred_at=now(),
            timezone="UTC",
            text="synthetic",
            content_hash="synthetic",
            channel_id="-1001234567",
        )
        db.add(source)
        db.flush()
        job = Job(workspace_id=workspace, source_event_id=source.id, state="succeeded", result={})
        db.add_all(
            [
                job,
                IntegrationConnection(
                    workspace_id=workspace,
                    provider="telegram",
                    external_workspace_id="-1001234567",
                    status="connected",
                    config={},
                ),
                ChannelRoute(
                    workspace_id=workspace,
                    project_id=project,
                    provider="telegram",
                    external_workspace_id="-1001234567",
                    channel_id="-1001234567",
                    enabled=True,
                ),
            ]
        )
        db.commit()
        job_id = job.id

    class Fake:
        calls = 0

        async def send_message(self, *args, **kwargs):
            self.calls += 1
            with factory() as observer:
                result = observer.get(Job, job_id).result
                assert result["telegram_delivery"] == "inflight"
                assert result["telegram_delivery_claimed_at"]
            assert await send_results(self, factory) is False

    fake = Fake()
    assert asyncio.run(send_results(fake, factory)) is True
    assert asyncio.run(send_results(fake, factory)) is False
    assert fake.calls == 1
    engine.dispose()


@pytest.mark.parametrize(
    "claimed_at", ["2026-11-30T10:00:00", 123], ids=["legacy-naive", "malformed-type"]
)
def test_stale_claim_bad_timestamp_fails_closed_without_starving_sender(claimed_at):
    # Legacy/malformed claim clocks must become uncertain, not crash every sender tick.
    job = SimpleNamespace(
        result={"telegram_delivery": "inflight", "telegram_delivery_claimed_at": claimed_at}
    )
    commits = []
    db = SimpleNamespace(
        scalars=lambda query: SimpleNamespace(all=lambda: [job]),
        commit=lambda: commits.append(True),
    )
    assert (
        expire_stale_claims(
            db, "telegram", "telegram_delivery", current=datetime(2026, 11, 30, 12, tzinfo=UTC)
        )
        == 1
    )
    assert job.result["telegram_delivery"] == "uncertain"
    assert commits == [True]


def test_fresh_claim_not_released_or_resent():
    current = datetime(2026, 11, 30, 12, tzinfo=UTC)
    job = SimpleNamespace(
        result={
            "discord_delivery": "inflight",
            "discord_delivery_claimed_at": (current - timedelta(minutes=1)).isoformat(),
        }
    )
    db = SimpleNamespace(
        scalars=lambda query: SimpleNamespace(all=lambda: [job]),
        commit=lambda: pytest.fail("fresh claim must remain in flight"),
    )
    assert expire_stale_claims(db, "discord", "discord_delivery", current=current) == 0
    assert job.result["discord_delivery"] == "inflight"
