"""Messenger UI transport simulated, canonical DB/engine real and shared.
No live Telegram calls or user tokens. Demonstrates text→job→same task→in-chat review.
"""

import asyncio

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import create_demo
from app.config import settings
from app.db import (
    Base,
    ChannelRoute,
    ExternalIdentity,
    IntegrationConnection,
    SourceEvent,
    Task,
    Workspace,
)
from app.schemas import Candidate, Extraction, GroundedQuote, TaskPatch
from app.telegram_bot import process_update, send_results
from app.worker import run_once


@pytest.fixture
def bot_store(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        session = create_demo(db)
        workspace = db.get(Workspace, session["workspace"]["id"])
        workspace.synthetic = False
        db.add(
            IntegrationConnection(
                workspace_id=workspace.id,
                provider="telegram",
                external_workspace_id="-123",
                status="connected",
                config={"project_id": session["project"]["id"], "voice_consent": False},
            )
        )
        db.add(
            ChannelRoute(
                workspace_id=workspace.id,
                project_id=session["project"]["id"],
                provider="telegram",
                external_workspace_id="-123",
                channel_id="-123",
                enabled=True,
            )
        )
        db.add(
            ExternalIdentity(
                workspace_id=workspace.id,
                person_id=session["person"]["id"],
                provider="telegram",
                external_workspace_id="-123",
                external_user_id="42",
                verified=True,
            )
        )
        db.commit()
    monkeypatch.setattr(settings, "llm_base_url", "https://provider.invalid/v1")
    monkeypatch.setattr(settings, "llm_model", "synthetic-only")
    from pydantic import SecretStr

    monkeypatch.setattr(settings, "llm_api_key", SecretStr("synthetic-not-live"))
    yield factory, session
    engine.dispose()


class FakeMessenger:
    def __init__(self):
        self.sent = []
        self.callbacks = []

    async def send_message(self, chat_id, text, reply_markup=None, **kwargs):
        self.sent.append({"chat_id": chat_id, "text": text, "keyboard": reply_markup})
        return {"message_id": len(self.sent)}

    async def answer_callback_query(self, callback_query_id, text=None):
        self.callbacks.append(callback_query_id)


def event(update, text, user=42):
    return {
        "update_id": update,
        "message": {
            "message_id": update,
            "from": {"id": user, "is_bot": False},
            "chat": {"id": -123, "type": "group"},
            "date": 1795842000,
            "text": text,
        },
    }


def extractor(db, source):
    operation = "CREATE" if "nhận làm" in source.text else "PATCH"
    existing = db.scalar(
        select(Task).where(
            Task.workspace_id == source.workspace_id, Task.title == "Tài liệu kiểm thử Telegram"
        )
    )
    return Extraction(
        items=[
            Candidate(
                operation=operation,
                title="Tài liệu kiểm thử Telegram",
                target_task_id=existing.id if existing else None,
                owner_ref=source.actor_id if operation == "CREATE" else None,
                deadline_raw="01/12/2026" if operation == "PATCH" else None,
                patch=TaskPatch(),
                evidence=[
                    GroundedQuote(
                        source_event_id=source.id, quote=source.text, start=0, end=len(source.text)
                    )
                ],
                acceptance_state="explicit",
            )
        ]
    )


def test_message_to_job_task_update_feedback_and_replay(bot_store):
    factory, session = bot_store
    client = FakeMessenger()
    submitted = asyncio.run(
        process_update(event(1, "Tôi nhận làm tài liệu kiểm thử Telegram."), client, factory)
    )
    assert submitted["job_id"]
    assert run_once(factory, extractor=extractor)
    assert asyncio.run(send_results(client, factory))
    with factory() as db:
        task = db.scalar(select(Task).where(Task.title == "Tài liệu kiểm thử Telegram"))
        task_id = task.id
        assert task.workspace_id == session["workspace"]["id"]
    assert client.sent[-1]["keyboard"]["inline_keyboard"][0][0]["callback_data"].startswith(
        "v:" + task_id
    )
    assert (
        asyncio.run(
            process_update(event(1, "Tôi nhận làm tài liệu kiểm thử Telegram."), client, factory)
        )["reason"]
        == "DUPLICATE_UPDATE"
    )
    asyncio.run(
        process_update(
            event(2, "Dời tài liệu kiểm thử Telegram sang 01/12/2026, đã chốt."), client, factory
        )
    )
    assert run_once(factory, extractor=extractor)
    assert asyncio.run(send_results(client, factory))
    with factory() as db:
        tasks = db.scalars(select(Task).where(Task.title == "Tài liệu kiểm thử Telegram")).all()
        assert len(tasks) == 1 and tasks[0].id == task_id and tasks[0].due_date == "2026-12-01"
    assert not asyncio.run(send_results(client, factory))


def test_unenrolled_user_does_not_ingest(bot_store):
    factory, _ = bot_store
    client = FakeMessenger()
    assert (
        asyncio.run(process_update(event(1, "Tôi nhận làm việc.", user=999), client, factory))[
            "reason"
        ]
        == "CHAT_OR_USER_NOT_ENROLLED"
    )
    with factory() as db:
        assert not db.scalars(select(SourceEvent).where(SourceEvent.provider == "telegram")).all()


def test_mine_pause_commands_in_chat(bot_store):
    factory, _ = bot_store
    client = FakeMessenger()
    asyncio.run(process_update(event(1, "/mine"), client, factory))
    assert "FOLLOWTHROUGH" in client.sent[-1]["text"]
    asyncio.run(process_update(event(2, "/pause"), client, factory))
    assert (
        asyncio.run(process_update(event(3, "Tôi nhận làm việc."), client, factory))["reason"]
        == "CHAT_OR_USER_NOT_ENROLLED"
    )
