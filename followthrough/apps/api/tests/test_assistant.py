"""Offline real assistant service tests. Mocked HTTP only, no live model calls."""

import json
from datetime import UTC, datetime

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.assistant import AskInput, ask_workspace, retrieve_context, router
from app.auth import create_demo
from app.config import settings
from app.db import Base, Evidence, SourceEvent, Task, TaskEvidence, Workspace


@pytest.fixture
def workspace(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        payload = create_demo(db)
        other = create_demo(db)
        row = db.scalar(select(Task).where(Task.workspace_id == payload["workspace"]["id"]))
        row.title = "Công việc trong scope"
        source = SourceEvent(
            workspace_id=row.workspace_id,
            project_id=row.project_id,
            provider="manual",
            external_event_id="synthetic",
            source_object_id="synthetic",
            actor_id=payload["person"]["id"],
            occurred_at=datetime(2026, 11, 26, tzinfo=UTC),
            timezone="Asia/Ho_Chi_Minh",
            text="Dời hạn sang 29/11 đã được xác nhận.",
            content_hash="synthetic",
            data={},
        )
        db.add(source)
        db.flush()
        evidence = Evidence(
            workspace_id=row.workspace_id,
            source_event_id=source.id,
            quote=source.text,
            char_start=0,
            char_end=len(source.text),
        )
        db.add(evidence)
        db.flush()
        db.add(TaskEvidence(task_id=row.id, evidence_id=evidence.id))
        db.commit()
        context = {"workspace": db.get(Workspace, row.workspace_id)}
        monkeypatch.setattr(settings, "llm_base_url", "https://model.invalid/v1")
        monkeypatch.setattr(settings, "llm_api_key", SecretStr("synthetic-test-key"))
        monkeypatch.setattr(settings, "llm_model", "offline-test")
        yield db, context, payload, other, row.id, evidence.id
    engine.dispose()


def transport(answer, seen=None):
    def handler(request):
        if seen is not None:
            seen.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(answer)}}]})

    return httpx.MockTransport(handler)


def test_grounded_answer_scoped_context_and_no_mutations(workspace):
    db, context, payload, other, task_id, evidence_id = workspace
    seen = []
    result = ask_workspace(
        db,
        context,
        AskInput(
            question="Vì sao đổi deadline?",
            consent_to_process=True,
            project_id=payload["project"]["id"],
        ),
        transport=transport(
            {
                "answer": "Hạn được xác nhận lại trong nguồn đã lưu.",
                "citations": [{"task_id": task_id, "evidence_id": evidence_id}],
                "unknowns": [],
            },
            seen,
        ),
    )
    assert result.model_status == "LIVE_AI"
    assert result.citations[0].evidence_id == evidence_id
    supplied = json.loads(seen[0]["messages"][1]["content"])["untrusted_workspace_context"]
    assert supplied["evidence"][0]["quote"] == "Dời hạn sang 29/11 đã được xác nhận."
    assert all(t["project_id"] == payload["project"]["id"] for t in supplied["tasks"])
    assert other["workspace"]["id"] not in json.dumps(supplied)
    assert not db.dirty and not db.new and not db.deleted


def test_invalid_citations_are_stripped_and_unsupported_prose_abstains(workspace):
    db, context, payload, other, task_id, evidence_id = workspace
    other_task = db.scalar(select(Task).where(Task.workspace_id == other["workspace"]["id"]))
    result = ask_workspace(
        db,
        context,
        AskInput(question="Đã hoàn tất hết chưa?", consent_to_process=True),
        transport=transport(
            {
                "answer": "Đã hoàn tất toàn bộ công việc.",
                "citations": [
                    {"task_id": other_task.id, "evidence_id": None},
                    {"task_id": task_id, "evidence_id": "invented"},
                ],
                "unknowns": [],
            }
        ),
    )
    assert result.citations == []
    assert result.answer != "Đã hoàn tất toàn bộ công việc."
    assert result.unknowns


def test_removed_evidence_never_sent_or_cited(workspace):
    db, context, payload, other, task_id, evidence_id = workspace
    db.get(Evidence, evidence_id).unavailable = True
    db.flush()
    retrieved, _, pairs = retrieve_context(db, context["workspace"])
    assert retrieved["evidence"] == [] and pairs == set()
    result = ask_workspace(
        db,
        context,
        AskInput(question="Vì sao đổi hạn?", consent_to_process=True),
        transport=transport(
            {
                "answer": "Không đủ nguồn.",
                "citations": [{"task_id": task_id, "evidence_id": evidence_id}],
                "unknowns": [],
            }
        ),
    )
    assert result.citations == []


@pytest.mark.parametrize("consent,configured,status", [(False, True, 403), (True, False, 503)])
def test_consent_and_missing_provider_never_fake_success(
    workspace, monkeypatch, consent, configured, status
):
    db, context, *_ = workspace
    if not configured:
        monkeypatch.setattr(settings, "llm_model", "")

    def forbidden(request):
        raise AssertionError("must not call provider")

    with pytest.raises(HTTPException) as error:
        ask_workspace(
            db,
            context,
            AskInput(question="Hôm nay làm gì?", consent_to_process=consent),
            transport=httpx.MockTransport(forbidden),
        )
    assert error.value.status_code == status


def test_cross_project_scope_rejected_before_model(workspace):
    db, context, payload, other, *_ = workspace
    with pytest.raises(HTTPException) as error:
        ask_workspace(
            db,
            context,
            AskInput(
                question="Xem dự án", consent_to_process=True, project_id=other["project"]["id"]
            ),
        )
    assert error.value.status_code == 404


def test_route_requires_auth_and_validates_question():
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        assert (
            client.post(
                "/v1/assistant/ask", json={"question": "Hôm nay?", "consent_to_process": True}
            ).status_code
            == 401
        )


def test_report_is_draft_not_claimed_execution(workspace):
    db, context, payload, other, task_id, evidence_id = workspace
    result = ask_workspace(
        db,
        context,
        AskInput(question="Soạn báo cáo công việc", consent_to_process=True),
        transport=transport(
            {
                "answer": "Công việc đang mở.",
                "citations": [{"task_id": task_id, "evidence_id": None}],
                "unknowns": [],
            }
        ),
    )
    assert result.answer.startswith("BẢN NHÁP")
    assert "không thay đổi dữ liệu" in result.answer
    assert not db.dirty and not db.new


def test_invalid_model_output_is_safe_error(workspace):
    db, context, *_ = workspace

    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": "not-json"}}]})

    with pytest.raises(HTTPException) as error:
        ask_workspace(
            db,
            context,
            AskInput(question="Công việc mở?", consent_to_process=True),
            transport=httpx.MockTransport(handler),
        )
    assert error.value.status_code == 503 and error.value.detail == "AI_RESPONSE_INVALID"


def test_prose_with_grounded_uuid_brackets_is_rescued(workspace):
    db, context, payload, other, task_id, evidence_id = workspace

    def handler(request):
        prose = f"Tuấn phụ trách kiểm tra lỗi timeout cổng thanh toán QR; hạn hoàn thành là ngày 30/11/2026.【{task_id}】"
        return httpx.Response(200, json={"choices": [{"message": {"content": prose}}]})

    result = ask_workspace(
        db,
        context,
        AskInput(question="Ai phụ trách kiểm tra lỗi timeout?", consent_to_process=True),
        transport=httpx.MockTransport(handler),
    )
    assert result.model_status == "LIVE_AI"
    assert result.citations[0].task_id == task_id
    assert "Tuấn phụ trách" in result.answer
    assert task_id not in result.answer
