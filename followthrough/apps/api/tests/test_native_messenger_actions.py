"""Native chat action mechanics: isolated canonical DB, no live provider calls."""

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth import create_demo
from app.db import Base, Evidence, Person, Proposal, SourceEvent, Task, now
from app.messenger_actions import apply_action


def test_native_review_view_undo_and_tenant_authority():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(engine, expire_on_commit=False)() as db:
        session = create_demo(db)
        other = create_demo(db)
        workspace = session["workspace"]["id"]
        admin = db.get(Person, session["person"]["id"])
        member = db.scalar(
            select(Person).where(Person.workspace_id == workspace, Person.role == "member")
        )
        source = SourceEvent(
            workspace_id=workspace,
            project_id=session["project"]["id"],
            provider="discord",
            external_event_id="native",
            source_object_id="native",
            occurred_at=now(),
            timezone="Asia/Ho_Chi_Minh",
            text="An nhận viết tài liệu.",
            content_hash="synthetic",
            data={},
        )
        db.add(source)
        db.flush()
        evidence = Evidence(
            workspace_id=workspace,
            source_event_id=source.id,
            quote=source.text,
            char_start=0,
            char_end=len(source.text),
        )
        db.add(evidence)
        db.flush()
        proposal = Proposal(
            workspace_id=workspace,
            project_id=source.project_id,
            operation="CREATE",
            title="Tài liệu chat",
            patch={"title": "Tài liệu chat", "owner_id": member.id},
            evidence_ids=[evidence.id],
            status="pending",
        )
        db.add(proposal)
        db.flush()
        with pytest.raises(HTTPException) as denied:
            apply_action(db, workspace, member, "a", proposal.id, 0, "discord")
        assert denied.value.status_code == 403
        accepted = apply_action(db, workspace, admin, "a", proposal.id, 0, "discord")
        db.flush()
        task = db.get(Task, accepted["task_id"])
        assert task.owner_id == member.id
        viewed = apply_action(db, workspace, member, "v", task.id, task.version, "discord")
        assert task.id in viewed["message"]
        from app.workflow import mutate

        mutate(db, workspace, task.id, task.version, {"status": "done"}, "manual:test", manual=True)
        db.flush()
        undone = apply_action(db, workspace, member, "u", task.id, task.version, "discord")
        assert undone["task_id"] == task.id and task.status == "open"
        foreign = db.get(Person, other["person"]["id"])
        with pytest.raises(HTTPException) as denied:
            apply_action(db, workspace, foreign, "v", task.id, task.version, "discord")
        assert denied.value.status_code == 403
        with pytest.raises(HTTPException) as stale:
            apply_action(db, workspace, admin, "a", proposal.id, 0, "discord")
        assert stale.value.status_code == 409
    engine.dispose()
