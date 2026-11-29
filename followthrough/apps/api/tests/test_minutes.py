"""Meeting output is confirmed canonical work plus separate pending review, not fabricated minutes."""

from datetime import UTC, datetime

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth import create_demo
from app.db import Base, Evidence, Proposal, SourceEvent, Workspace
from app.minutes import build_minutes, markdown_minutes
from app.workflow import create_task


def test_minutes_export_confirmed_owner_pending_and_exact_source():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(engine, expire_on_commit=False)() as db:
        session = create_demo(db)
        source = SourceEvent(
            workspace_id=session["workspace"]["id"],
            project_id=session["project"]["id"],
            provider="meeting",
            external_event_id="minutes",
            source_object_id="minutes",
            actor_id=session["person"]["id"],
            occurred_at=datetime(2026, 11, 29, tzinfo=UTC),
            timezone="Asia/Ho_Chi_Minh",
            text="An nhận làm tài liệu TEF.",
            content_hash="synthetic",
            data={},
        )
        db.add(source)
        db.flush()
        evidence = Evidence(
            workspace_id=source.workspace_id,
            source_event_id=source.id,
            quote=source.text,
            char_start=0,
            char_end=len(source.text),
        )
        db.add(evidence)
        db.flush()
        task = create_task(
            db,
            source.workspace_id,
            source.project_id,
            {"title": "Tài liệu TEF", "owner_id": session["person"]["id"]},
            "manual:test",
            [evidence.id],
        )
        db.add(
            Proposal(
                workspace_id=source.workspace_id,
                project_id=source.project_id,
                operation="CREATE",
                title="Việc chưa chốt",
                patch={},
                evidence_ids=[evidence.id],
                status="pending",
            )
        )
        db.flush()
        context = {"workspace": db.get(Workspace, source.workspace_id)}
        value = build_minutes(db, context, source.id)
        assert value["tasks"][0]["id"] == task.id
        assert value["pending"][0]["title"] == "Việc chưa chốt"
        text = markdown_minutes(value)
        assert source.text in text and task.id in text
        assert "Cần người chính kiểm tra" in text
        other = create_demo(db)
        with pytest.raises(HTTPException) as error:
            build_minutes(db, {"workspace": db.get(Workspace, other["workspace"]["id"])}, source.id)
        assert error.value.status_code == 404
    engine.dispose()
