"""Synthetic grounding, isolation, manual-lock and event-order checks."""

from datetime import UTC, datetime

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth import create_demo
from app.db import Base, SourceEvent, Task
from app.engine import process_extraction
from app.schemas import Candidate, Extraction, GroundedQuote, TaskPatch
from app.workflow import mutate


@pytest.fixture
def context():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(engine, expire_on_commit=False)() as db:
        payload = create_demo(db)
        source = SourceEvent(
            workspace_id=payload["workspace"]["id"],
            project_id=payload["project"]["id"],
            provider="manual",
            external_event_id="test",
            source_object_id="test",
            actor_id=payload["person"]["id"],
            occurred_at=datetime(2026, 11, 26, tzinfo=UTC),
            timezone="Asia/Ho_Chi_Minh",
            text="An xác nhận hoàn thành tài liệu.",
            content_hash="synthetic",
            data={},
        )
        db.add(source)
        db.flush()
        yield db, payload, source
    engine.dispose()


def candidate(source, **kwargs):
    return Candidate(
        operation="CREATE",
        title="Tài liệu",
        evidence=[
            GroundedQuote(
                source_event_id=source.id, quote=source.text, start=0, end=len(source.text)
            )
        ],
        acceptance_state="explicit",
        **kwargs,
    )


def test_removed_source_cannot_commit_any_model_extraction(context):
    db, _, source = context
    source.data = {"removed": True}
    with pytest.raises(ValueError, match="SOURCE_REMOVED"):
        process_extraction(db, source, Extraction(items=[candidate(source)]))


def test_hallucinated_quote_or_source_id_dropped(context):
    db, payload, source = context
    for evidence in [
        GroundedQuote(source_event_id=source.id, quote="invented", start=0, end=8),
        GroundedQuote(
            source_event_id="another-source", quote=source.text, start=0, end=len(source.text)
        ),
    ]:
        item = Candidate(
            operation="CREATE", title="Invented", evidence=[evidence], acceptance_state="explicit"
        )
        result = process_extraction(db, source, Extraction(items=[item]))
        assert result["ignored"] == 1
        assert result["task_ids"] == []


def test_cross_workspace_model_target_never_committed(context):
    db, payload, source = context
    other = create_demo(db)
    target = db.scalar(select(Task).where(Task.workspace_id == other["workspace"]["id"]))
    item = candidate(source)
    item.operation = "PATCH"
    item.target_task_id = target.id
    item.patch = TaskPatch(status="done")
    result = process_extraction(db, source, Extraction(items=[item]))
    assert result["task_ids"] == []
    assert target.status != "done"


def test_patch_completion_cannot_bypass_review(context):
    db, payload, source = context
    task = db.scalar(select(Task).where(Task.workspace_id == payload["workspace"]["id"]))
    item = candidate(source)
    item.operation = "PATCH"
    item.target_task_id = task.id
    item.patch = TaskPatch(status="done")
    result = process_extraction(db, source, Extraction(items=[item]))
    assert result["task_ids"] == []
    assert task.status != "done"
    from app.db import Proposal

    assert db.get(Proposal, result["proposal_ids"][0]).operation == "COMPLETE"


def test_unknown_owner_stays_review_not_guessed(context):
    db, payload, source = context
    item = candidate(source, owner_ref="invented-person")
    result = process_extraction(db, source, Extraction(items=[item]))
    assert result["task_ids"] == []
    assert len(result["proposal_ids"]) == 1


def test_model_date_not_in_source_not_committed(context):
    db, payload, source = context
    item = candidate(source, deadline_raw="29/11", patch=TaskPatch(due_date="2026-11-29"))
    result = process_extraction(db, source, Extraction(items=[item]))
    assert result["task_ids"] == []


def test_manual_lock_and_late_event_prevent_overwrite(context):
    db, payload, source = context
    task = db.scalar(select(Task).where(Task.workspace_id == payload["workspace"]["id"]))
    task.last_source_at = datetime(2026, 11, 27, tzinfo=UTC)
    db.flush()
    with pytest.raises(HTTPException, match="LATE_SOURCE_CONFLICT"):
        mutate(
            db,
            task.workspace_id,
            task.id,
            task.version,
            {"title": "late"},
            "ai",
            source_at=datetime(2026, 11, 26, tzinfo=UTC),
        )
    mutate(
        db,
        task.workspace_id,
        task.id,
        task.version,
        {"title": "Human confirmed"},
        "manual:test",
        manual=True,
    )
    with pytest.raises(HTTPException, match="MANUAL_LOCK_CONFLICT"):
        mutate(db, task.workspace_id, task.id, task.version, {"title": "AI overwrite"}, "ai")
    assert task.title == "Human confirmed"


def test_cross_workspace_owner_not_assignable(context):
    db, payload, source = context
    other = create_demo(db)
    task = db.scalar(select(Task).where(Task.workspace_id == payload["workspace"]["id"]))
    with pytest.raises(HTTPException):
        mutate(
            db,
            task.workspace_id,
            task.id,
            task.version,
            {"owner_id": other["person"]["id"]},
            "manual:test",
            manual=True,
        )


def test_deterministic_quote_span_repair_rescues_off_by_n_offsets(context):
    db, payload, source = context
    # Simulate an LLM that extracted an exact substring quote but miscounted start/end indices by +5
    exact_quote = "xác nhận hoàn thành tài liệu."
    true_start = source.text.find(exact_quote)
    assert true_start > 0
    item = Candidate(
        operation="CREATE",
        title="Tài liệu đã neo lại tọa độ",
        owner_ref=payload["person"]["id"],
        evidence=[
            GroundedQuote(
                source_event_id=source.id,
                quote=exact_quote,
                start=true_start + 5,
                end=true_start + len(exact_quote) + 5,
            )
        ],
        acceptance_state="explicit",
    )
    result = process_extraction(db, source, Extraction(items=[item]))
    assert result["ignored"] == 0
    assert len(result["task_ids"]) == 1
    from app.db import Evidence

    saved_ev = db.scalar(select(Evidence).where(Evidence.source_event_id == source.id))
    assert saved_ev.char_start == true_start
    assert saved_ev.char_end == true_start + len(exact_quote)
    assert source.text[saved_ev.char_start : saved_ev.char_end] == exact_quote


def test_asymmetric_candidates_ranks_matching_task_first_in_long_transcript(context):
    from app.engine import candidates
    from app.workflow import create_task

    db, payload, source = context
    target = create_task(
        db,
        payload["workspace"]["id"],
        payload["project"]["id"],
        {"title": "Vá lỗi chậm đối soát thanh toán VietQR ca tối"},
        "manual:test",
    )
    db.flush()
    source.text = (
        "Biên bản họp giao ban dài: "
        + ("Thảo luận chung về quy trình vận hành hệ thống. " * 25)
        + "An nhận xử lý việc vá lỗi chậm đối soát thanh toán VietQR ca tối trước ngày mai."
    )
    ranked = candidates(db, source)
    assert ranked[0].id == target.id
