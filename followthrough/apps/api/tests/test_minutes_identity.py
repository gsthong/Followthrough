"""Pure synthetic minutes regression: requester belongs to task-linked evidence only."""

from datetime import UTC, datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth import create_demo
from app.db import Base, Evidence, Person, SourceEvent, TaskEvidence, Workspace
from app.minutes import build_minutes
from app.workflow import create_task


def test_multiple_assigners_are_not_broadcast_to_every_task_in_minutes():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with sessionmaker(engine, expire_on_commit=False)() as db:
            payload = create_demo(db)
            workspace_id, project_id = payload["workspace"]["id"], payload["project"]["id"]
            from sqlalchemy import select

            people = {
                person.display_name: person
                for person in db.scalars(select(Person).where(Person.workspace_id == workspace_id))
            }
            alice = Person(
                workspace_id=workspace_id, display_name="Alice", aliases=["Alice"], role="member"
            )
            db.add(alice)
            db.flush()
            text = "Bảo: An làm tài liệu API nhé.\nAlice: Tuấn làm slide báo cáo nhé."
            source = SourceEvent(
                workspace_id=workspace_id,
                project_id=project_id,
                provider="meeting",
                external_event_id="synthetic-multi-requester",
                source_object_id="synthetic-multi-requester",
                revision="1",
                actor_id=people["Tuấn"].id,
                occurred_at=datetime(2026, 11, 29, 3, tzinfo=UTC),
                timezone="Asia/Ho_Chi_Minh",
                text=text,
                content_hash="synthetic",
                data={},
            )
            db.add(source)
            db.flush()
            expected = {}
            for title, owner, requester, quote in [
                ("Tài liệu API", people["An"], people["Bảo"], "An làm tài liệu API nhé."),
                ("Slide báo cáo", people["Tuấn"], alice, "Tuấn làm slide báo cáo nhé."),
            ]:
                start = text.index(quote)
                evidence = Evidence(
                    workspace_id=workspace_id,
                    source_event_id=source.id,
                    quote=quote,
                    char_start=start,
                    char_end=start + len(quote),
                )
                db.add(evidence)
                db.flush()
                task = create_task(
                    db,
                    workspace_id,
                    project_id,
                    {"title": title, "owner_id": owner.id},
                    "manual:synthetic",
                )
                db.add(TaskEvidence(task_id=task.id, evidence_id=evidence.id))
                expected[task.id] = (owner.id, requester.id)
            db.flush()
            result = build_minutes(db, {"workspace": db.get(Workspace, workspace_id)}, source.id)
            assert len(result["tasks"]) == 2
            for task in result["tasks"]:
                owner_id, requester_id = expected[task["id"]]
                assert task["owner_id"] == owner_id
                assert task["requester_ids"] == [requester_id]
    finally:
        engine.dispose()
