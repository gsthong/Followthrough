"""Stage 2 offline verification: bilingual hybrid retrieval, structured decisions, chunking, date options, and honest empty-set answers."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.assistant import AskInput, ask_workspace, retrieve_context
from app.auth import create_demo
from app.chunking import split_transcript_chunks
from app.config import settings
from app.db import (
    Base,
    Decision,
    Evidence,
    Person,
    Proposal,
    SourceEvent,
    TaskEvidence,
    Workspace,
)
from app.engine import candidates, process_extraction
from app.extraction import extract_live, resolve_date, suggest_date_options
from app.retrieval import embed_text, rank_tasks_for_source
from app.schemas import Candidate, DecisionItem, Extraction, GroundedQuote
from app.serialize import proposal_json
from app.workflow import create_task


@pytest.fixture
def db_ctx():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        payload = create_demo(db)
        db.commit()
        yield db, payload
    engine.dispose()


def _make_source(db, payload, text, *, actor_id=None, channel_id=None, thread_id=None, idx="s1"):
    src = SourceEvent(
        workspace_id=payload["workspace"]["id"],
        project_id=payload["project"]["id"],
        provider="slack" if channel_id else "manual",
        external_event_id=f"ext-{idx}",
        source_object_id=f"obj-{idx}",
        revision="1",
        actor_id=actor_id or payload["person"]["id"],
        occurred_at=datetime(2026, 12, 2, 3, 0, tzinfo=UTC),
        timezone="Asia/Ho_Chi_Minh",
        text=text,
        content_hash=f"hash-{idx}",
        channel_id=channel_id,
        thread_id=thread_id,
        data={},
    )
    db.add(src)
    db.flush()
    return src


def test_hybrid_retrieval_matches_cross_lingual_paraphrase_among_30_tasks(db_ctx):
    db, payload = db_ctx
    ws_id, proj_id = payload["workspace"]["id"], payload["project"]["id"]
    target = create_task(
        db, ws_id, proj_id, {"title": "Hoàn thiện tài liệu API thanh toán"}, "manual:test"
    )
    for i in range(30):
        create_task(
            db,
            ws_id,
            proj_id,
            {"title": f"Kiểm tra cấu hình môi trường staging lô #{i}", "due_date": "2026-12-10"},
            "manual:test",
        )
    db.flush()
    src = _make_source(db, payload, "cái payment doc dời sang T2 nhé", idx="xling")
    ranked = rank_tasks_for_source(db, src, limit=20)
    assert len(ranked) == 20
    assert ranked[0].id == target.id


def test_hybrid_retrieval_uses_available_evidence_and_respects_removed_or_other_tenant(db_ctx):
    db, payload = db_ctx
    ws_id, proj_id = payload["workspace"]["id"], payload["project"]["id"]
    target = create_task(db, ws_id, proj_id, {"title": "Cấu hình webhook đối tác"}, "manual:test")
    other = create_demo(db)
    foreign_task = create_task(
        db,
        other["workspace"]["id"],
        other["project"]["id"],
        {"title": "Tối ưu VietQR gateway"},
        "manual:test",
    )
    ev_src = _make_source(
        db,
        payload,
        "Tuấn nhớ xử lý mã QR bị timeout ở cổng VietQR ca tối nhé.",
        channel_id="C1",
        thread_id="T1",
        idx="ev1",
    )
    ev = Evidence(
        workspace_id=ws_id,
        source_event_id=ev_src.id,
        quote="mã QR bị timeout ở cổng VietQR ca tối",
        char_start=ev_src.text.find("mã QR"),
        char_end=ev_src.text.find("mã QR") + len("mã QR bị timeout ở cổng VietQR ca tối"),
    )
    db.add(ev)
    db.flush()
    db.add(TaskEvidence(task_id=target.id, evidence_id=ev.id))
    for i in range(15):
        create_task(db, ws_id, proj_id, {"title": f"Công việc phụ #{i}"}, "manual:test")
    db.flush()

    followup = _make_source(
        db,
        payload,
        "Vụ VietQR timeout đó dời sang ngày mai nhé",
        channel_id="C1",
        thread_id="T1",
        idx="fu1",
    )
    ranked = candidates(db, followup)
    assert ranked[0].id == target.id
    assert all(t.id != foreign_task.id for t in ranked)

    # Once evidence is marked unavailable, its term must no longer drive retrieval.
    ev.unavailable = True
    followup.thread_id = None
    for idx_extra in range(3):
        t = create_task(
            db, ws_id, proj_id, {"title": f"Kiểm thử hệ thống định kỳ #{idx_extra}"}, "manual:test"
        )
        t.updated_at = datetime(2026, 12, 3, tzinfo=UTC) + timedelta(minutes=idx_extra)
    target.updated_at = datetime(2026, 11, 1, tzinfo=UTC)
    db.flush()
    ranked_no_thread = candidates(db, followup)
    assert ranked_no_thread
    assert ranked_no_thread[0].id != target.id


def test_optional_dense_embedding_channel_boosts_semantic_match(db_ctx, monkeypatch):
    db, payload = db_ctx
    ws_id, proj_id = payload["workspace"]["id"], payload["project"]["id"]
    monkeypatch.setattr(settings, "embedding_base_url", "https://emb.invalid/v1")
    monkeypatch.setattr(settings, "embedding_api_key", SecretStr("test-key"))
    monkeypatch.setattr(settings, "embedding_model", "text-embedding-test")

    t1 = create_task(db, ws_id, proj_id, {"title": "Nhiệm vụ Alpha"}, "manual:test")
    t1.embedding = [0.0, 1.0, 0.0]
    t2 = create_task(db, ws_id, proj_id, {"title": "Nhiệm vụ Beta"}, "manual:test")
    t2.embedding = [1.0, 0.0, 0.0]
    db.flush()

    def handler(request):
        return httpx.Response(200, json={"data": [{"embedding": [10.0, 0.0, 0.0]}]})

    vec = embed_text("truy vấn ngữ nghĩa", transport=httpx.MockTransport(handler))
    assert vec == [1.0, 0.0, 0.0]
    from app.retrieval import rank_tasks

    ranked = rank_tasks("truy vấn ngữ nghĩa", [t1, t2], query_embedding=vec, limit=2)
    assert ranked[0].id == t2.id


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("trước 17h thứ sáu", "2026-12-04"),
        ("17:00 ngày mai", "2026-12-03"),
        ("9h30 sáng t2 tuần sau", "2026-12-07"),
        ("trước 18h 10/12", "2026-12-10"),
        ("cuối tuần", None),
        ("đầu tuần sau", None),
        ("cuối tháng", None),
    ],
)
def test_resolve_date_time_prefixes_and_ambiguous_suggestions(raw, expected):
    anchor = datetime(2026, 12, 2, 3, tzinfo=UTC)  # Wednesday 2026-12-02 in Asia/Ho_Chi_Minh
    resolved, unknowns = resolve_date(raw, anchor, "Asia/Ho_Chi_Minh")
    assert resolved == expected
    assert bool(unknowns) == (expected is None)


def test_ambiguous_date_and_owner_populate_clarification_options(db_ctx):
    db, payload = db_ctx
    ws_id = payload["workspace"]["id"]
    # Ensure two distinct people both match alias "An"
    an2 = Person(workspace_id=ws_id, display_name="Nguyễn An", aliases=["An"], role="member")
    db.add(an2)
    db.flush()
    an1 = db.scalar(select(Person).where(Person.workspace_id == ws_id, Person.display_name == "An"))
    an1.aliases = ["Đặng An", "An"]
    db.flush()

    text = "Anh An gửi bản draft cuối tuần giúp mình nhé."
    src = _make_source(db, payload, text, idx="clar1")
    extraction = Extraction(
        items=[
            Candidate(
                operation="CREATE",
                title="Gửi bản draft",
                owner_ref="Anh An",
                deadline_raw="cuối tuần",
                evidence=[
                    GroundedQuote(source_event_id=src.id, quote=text, start=0, end=len(text))
                ],
                acceptance_state="explicit",
            )
        ]
    )
    res = process_extraction(db, src, extraction)
    prop = db.get(Proposal, res["proposal_ids"][0])
    assert prop.operation == "CREATE"
    opts = proposal_json(db, prop)["clarification_options"]
    assert len(opts["owner_candidates"]) == 2
    assert {c["display_name"] for c in opts["owner_candidates"]} == {"An", "Nguyễn An"}
    assert [d["due_date"] for d in opts["due_date_options"]] == ["2026-12-05", "2026-12-06"]
    assert suggest_date_options("cuối tháng", datetime(2026, 12, 2, 3, tzinfo=UTC), "Asia/Ho_Chi_Minh")[
        -1
    ]["due_date"] == "2026-12-31"


def test_structured_decision_grounding_and_negation_guards(db_ctx):
    db, payload = db_ctx
    text = (
        "Mọi người thống nhất dùng PostgreSQL cho production luôn nhé. "
        "Nhóm chưa chốt chuyển sang Kafka đâu và nhóm không chọn MongoDB."
    )
    src = _make_source(db, payload, text, idx="dec1")
    good_quote = "thống nhất dùng PostgreSQL cho production luôn nhé"
    undecided_quote = "Nhóm chưa chốt chuyển sang Kafka đâu"
    negated_quote = "nhóm không chọn MongoDB"
    extraction = Extraction(
        items=[],
        decisions=[
            # Summary statement grounded cleanly via quote
            DecisionItem(
                statement="Chốt dùng PostgreSQL cho production",
                quote=good_quote,
                start=0,  # deliberately off; deterministic repair resolves exact offset
                end=10,
            ),
            # Undecided quote must be rejected even if statement drops 'chưa'
            DecisionItem(
                statement="Chốt chuyển sang Kafka",
                quote=undecided_quote,
                start=text.find(undecided_quote),
                end=text.find(undecided_quote) + len(undecided_quote),
            ),
            # Polarity reversal must be rejected
            DecisionItem(
                statement="Nhóm chọn MongoDB",
                quote=negated_quote,
                start=text.find(negated_quote),
                end=text.find(negated_quote) + len(negated_quote),
            ),
            # Preserved negation should be kept cleanly
            DecisionItem(
                statement="Nhóm không chọn MongoDB",
                quote=negated_quote,
                start=text.find(negated_quote),
                end=text.find(negated_quote) + len(negated_quote),
            ),
            # Unrelated quote with zero token overlap must be rejected
            DecisionItem(
                statement="Chốt tăng ngân sách Redis",
                quote=good_quote,
                start=0,
                end=len(good_quote),
            ),
        ],
    )
    process_extraction(db, src, extraction)
    db.flush()
    saved = db.scalars(select(Decision).where(Decision.workspace_id == payload["workspace"]["id"])).all()
    statements = [d.statement for d in saved]
    assert "Chốt dùng PostgreSQL cho production" in statements
    assert "Nhóm không chọn MongoDB" in statements
    assert "Chốt chuyển sang Kafka" not in statements
    assert "Nhóm chọn MongoDB" not in statements
    assert "Chốt tăng ngân sách Redis" not in statements
    for d in saved:
        ev = db.get(Evidence, d.evidence_ids[0])
        assert text[ev.char_start : ev.char_end] == ev.quote


def test_long_transcript_chunking_remaps_offsets_and_deduplicates_overlap(monkeypatch):
    for key, val in {
        "llm_base_url": "https://provider.invalid/v1",
        "llm_api_key": SecretStr("synthetic-key"),
        "llm_model": "mock-test",
        "llm_output_mode": "json_schema",
        "llm_timeout_seconds": 30.0,
    }.items():
        monkeypatch.setattr(settings, key, val)

    # Short text triggers strictly 1 request.
    calls = []
    short_src = SimpleNamespace(
        id="s-short",
        text="An làm checklist trước mai.",
        actor_id=None,
        occurred_at=datetime(2026, 12, 2, 3, tzinfo=UTC),
        timezone="Asia/Ho_Chi_Minh",
        project_id="p1",
    )

    def short_handler(request):
        calls.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"items":[],"decisions":[],"ignored":1}'}}]})

    extract_live(short_src, [], [], transport=httpx.MockTransport(short_handler))
    assert len(calls) == 1

    # Long multi-turn transcript (> 8,000 chars) splits cleanly into chunks and merges offsets.
    filler = [f"[{i:03d}] Minh: Cập nhật tiến độ sprint hiện tại đang ổn định như kế hoạch.\n" for i in range(130)]
    q1 = "An chốt hoàn thành API đối soát trước ngày mai nhé."
    q2 = "Tuấn cập nhật slide chung kết trước thứ Sáu nhé."
    filler.insert(5, q1 + "\n")
    filler.insert(120, q2 + "\n")
    full_text = "".join(filler)
    assert len(full_text) > 9000
    chunks = split_transcript_chunks(full_text, max_chars=4500, overlap_lines=2, max_chunks=10)
    assert len(chunks) >= 2

    long_src = SimpleNamespace(
        id="s-long",
        text=full_text,
        actor_id=None,
        occurred_at=datetime(2026, 12, 2, 3, tzinfo=UTC),
        timezone="Asia/Ho_Chi_Minh",
        project_id="p1",
    )
    chunk_calls = 0

    def long_handler(request):
        nonlocal chunk_calls
        import json

        chunk_calls += 1
        body = json.loads(request.content)
        chunk_text = json.loads(body["messages"][1]["content"])["untrusted_workspace_context"]["source"]["text"]
        items = []
        if q1 in chunk_text:
            pos = chunk_text.find(q1)
            items.append(
                {
                    "operation": "CREATE",
                    "title": "Hoàn thành API đối soát",
                    "owner_ref": "An",
                    "evidence": [{"source_event_id": "s-long", "quote": q1, "start": pos, "end": pos + len(q1)}],
                    "acceptance_state": "explicit",
                }
            )
        if q2 in chunk_text:
            pos = chunk_text.find(q2)
            items.append(
                {
                    "operation": "CREATE",
                    "title": "Cập nhật slide chung kết",
                    "owner_ref": "Tuấn",
                    "evidence": [{"source_event_id": "s-long", "quote": q2, "start": pos, "end": pos + len(q2)}],
                    "acceptance_state": "explicit",
                }
            )
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps({"items": items, "decisions": [], "ignored": 0})}}]})

    merged = extract_live(long_src, [], [], transport=httpx.MockTransport(long_handler))
    assert chunk_calls >= 2
    assert len(merged.items) == 2
    for item in merged.items:
        ev = item.evidence[0]
        assert full_text[ev.start : ev.end] == ev.quote


def test_assistant_verified_empty_set_and_hybrid_retrieval_over_40_tasks(db_ctx, monkeypatch):
    import json

    db, payload = db_ctx
    ws = db.get(Workspace, payload["workspace"]["id"])
    proj_id = payload["project"]["id"]
    for key, val in {
        "llm_base_url": "https://model.invalid/v1",
        "llm_api_key": SecretStr("synthetic-key"),
        "llm_model": "offline-test",
    }.items():
        monkeypatch.setattr(settings, key, val)

    # Create target older task first (35 newer tasks created after it -> would miss naive limit(30)).
    old_target = create_task(db, ws.id, proj_id, {"title": "Khắc phục lỗi thanh toán VietQR ca đêm"}, "manual:test")
    old_target.updated_at = datetime(2026, 11, 1, tzinfo=UTC)
    db.flush()
    for i in range(35):
        t = create_task(db, ws.id, proj_id, {"title": f"Đầu việc vận hành số {i}"}, "manual:test")
        t.updated_at = datetime(2026, 12, 1, tzinfo=UTC) + timedelta(minutes=i)
    db.flush()

    retrieved, retained_ids, _ = retrieve_context(db, ws, proj_id, question="Tình hình payment VietQR thế nào?")
    assert old_target.id in retained_ids
    assert retrieved["total_tasks_in_scope"] >= 36
    assert retrieved["retrieved_task_count"] == 30

    # Verified empty-set answer for 0 blocked tasks should NOT be overwritten by abstention fallback.
    seen = []

    def empty_blocked_handler(request):
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "answer": "Hiện chưa có công việc nào đang bị chặn trong không gian hiện tại.",
                                    "citations": [],
                                    "unknowns": [],
                                }
                            )
                        }
                    }
                ]
            },
        )

    ans = ask_workspace(
        db,
        {"workspace": ws},
        AskInput(question="Những công việc nào đang bị chặn?", consent_to_process=True),
        transport=httpx.MockTransport(empty_blocked_handler),
    )
    assert "Hiện chưa có công việc nào đang bị chặn" in ans.answer
    assert ans.citations == []

    # False positive claim when open tasks exist still abstains safely.
    def fake_all_done_handler(request):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "answer": "Đã hoàn tất toàn bộ công việc rồi.",
                                    "citations": [],
                                    "unknowns": [],
                                }
                            )
                        }
                    }
                ]
            },
        )

    abstained = ask_workspace(
        db,
        {"workspace": ws},
        AskInput(question="Đã xong hết chưa?", consent_to_process=True),
        transport=httpx.MockTransport(fake_all_done_handler),
    )
    assert "Chưa có đủ trích dẫn hợp lệ" in abstained.answer
