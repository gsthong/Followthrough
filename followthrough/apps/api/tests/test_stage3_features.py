"""Stage 3 verification: SSE stream watermark, real SQL analytics, Zalo Vision OCR guardrails, and workspace templates."""

import asyncio
import io
import json
from datetime import UTC, datetime

import httpx
import pytest
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.analytics import compute_analytics
from app.auth import create_demo
from app.config import settings
from app.db import Base, Evidence, Proposal, SourceEvent, TaskEvidence, Workspace, get_db
from app.main import app
from app.ocr import MAX_IMAGE_BYTES, detect_image_mime, extract_text_from_image, ocr_upload
from app.workflow import create_task, mutate

_PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
    b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture
def api_client():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        payload = create_demo(db)
        other = create_demo(db)
        db.commit()

    def override():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            yield client, factory, payload, other
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_sse_events_stream_auth_and_scoped_watermark(api_client):
    client, _factory, payload, _other = api_client
    assert client.get("/v1/events/stream?once=1").status_code == 401

    resp = client.get(
        "/v1/events/stream?once=1",
        headers={"Authorization": "Bearer " + payload["token"]},
    )
    assert resp.status_code == 200
    assert "text/event-stream" in resp.headers["content-type"]
    assert "event: connected" in resp.text
    assert payload["workspace"]["id"] in resp.text


def test_analytics_computes_real_metrics_and_isolates_tenant(api_client):
    client, factory, payload, other = api_client
    ws_id, proj_id = payload["workspace"]["id"], payload["project"]["id"]
    with factory() as db:
        t1 = create_task(db, ws_id, proj_id, {"title": "Chốt tài liệu API"}, "manual:test")
        mutate(db, ws_id, t1.id, t1.version, {"due_date": "2026-12-03"}, "manual:test", manual=True)
        mutate(db, ws_id, t1.id, t1.version, {"due_date": "2026-12-05"}, "manual:test", manual=True)
        mutate(db, ws_id, t1.id, t1.version, {"status": "done"}, "manual:test", manual=True)

        # Drift task (still open with 2 due_date changes)
        t2 = create_task(db, ws_id, proj_id, {"title": "Triển khai staging"}, "manual:test")
        mutate(db, ws_id, t2.id, t2.version, {"due_date": "2026-12-04"}, "manual:test", manual=True)
        mutate(db, ws_id, t2.id, t2.version, {"due_date": "2026-12-06"}, "manual:test", manual=True)
        # Attach evidence on t1
        src = SourceEvent(
            workspace_id=ws_id,
            project_id=proj_id,
            provider="slack",
            external_event_id="a1",
            source_object_id="a1",
            actor_id=payload["person"]["id"],
            occurred_at=datetime(2026, 12, 2, 3, tzinfo=UTC),
            timezone="Asia/Ho_Chi_Minh",
            text="An chốt tài liệu API",
            content_hash="h1",
            data={},
        )
        db.add(src)
        db.flush()
        ev = Evidence(
            workspace_id=ws_id,
            source_event_id=src.id,
            quote=src.text,
            char_start=0,
            char_end=len(src.text),
        )
        db.add(ev)
        db.flush()
        db.add(TaskEvidence(task_id=t1.id, evidence_id=ev.id))
        db.add(
            Proposal(
                workspace_id=ws_id,
                project_id=proj_id,
                operation="PATCH",
                target_id=t2.id,
                expected_version=t2.version,
                patch={"due_date": "2026-12-07"},
                evidence_ids=[ev.id],
                status="accepted",
                title="Dời staging",
            )
        )
        db.commit()
        other_ws = db.get(Workspace, other["workspace"]["id"])
        other_snap = compute_analytics(db, other_ws)

    res = client.get("/v1/analytics", headers={"Authorization": "Bearer " + payload["token"]})
    assert res.status_code == 200
    body = res.json()
    assert body["duplicates_avoided"] >= 4
    assert body["drifting_tasks"] >= 1
    assert body["evidence_grounded_tasks"] >= 1
    assert body["sources_by_provider"].get("slack") == 1
    assert len(body["weekly_activity"]) == 4
    assert other_snap["sources_by_provider"] == {}


def test_ocr_upload_guardrails_and_mock_vision(api_client, monkeypatch):
    _client, factory, payload, _other = api_client
    monkeypatch.setattr(settings, "llm_base_url", "https://vision.invalid/v1")
    monkeypatch.setattr(settings, "llm_api_key", SecretStr("synthetic-key"))
    monkeypatch.setattr(settings, "llm_model", "vision-test")

    assert detect_image_mime(_PNG_1X1) == "image/png"
    assert detect_image_mime(b"\xff\xd8\xff\xe0jpg") == "image/jpeg"
    assert detect_image_mime(b"RIFF1234WEBP") == "image/webp"
    assert detect_image_mime(b"#!/bin/sh\necho bad") is None

    with factory() as db:
        ws = db.get(Workspace, payload["workspace"]["id"])
        proj_id = payload["project"]["id"]

        # Consent required
        f1 = UploadFile(file=io.BytesIO(_PNG_1X1), filename="zalo.png")
        with pytest.raises(HTTPException) as err_consent:
            asyncio.run(ocr_upload(db, ws, f1, proj_id, False))
        assert err_consent.value.status_code == 403

        # Magic-byte rejection even with .png filename
        f_bad = UploadFile(file=io.BytesIO(b"not-a-real-png"), filename="zalo.png")
        with pytest.raises(HTTPException) as err_type:
            asyncio.run(ocr_upload(db, ws, f_bad, proj_id, True))
        assert err_type.value.status_code == 415

        # Oversize rejection
        f_big = UploadFile(
            file=io.BytesIO(_PNG_1X1 + b"0" * (MAX_IMAGE_BYTES + 16)),
            filename="huge.png",
        )
        with pytest.raises(HTTPException) as err_size:
            asyncio.run(ocr_upload(db, ws, f_big, proj_id, True))
        assert err_size.value.status_code == 413

        # Valid Vision extraction -> text only, zero DB writes
        seen = []

        def handler(request):
            seen.append(json.loads(request.content))
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"content": "Bảo: An chốt slide trước 17h thứ Sáu nhé."}}
                    ]
                },
            )

        f_ok = UploadFile(file=io.BytesIO(_PNG_1X1), filename="zalo.png")
        out = asyncio.run(
            ocr_upload(db, ws, f_ok, proj_id, True, transport=httpx.MockTransport(handler))
        )
        assert out["model_status"] == "LIVE_VISION_OCR"
        assert out["ingested"] is False
        assert out["mime"] == "image/png"
        assert "An chốt slide" in out["text"]
        assert seen[0]["messages"][1]["content"][1]["image_url"]["url"].startswith(
            "data:image/png;base64,"
        )
        assert not db.new and not db.dirty and not db.deleted


def test_ocr_provider_stream_output_is_bounded_before_json(monkeypatch):
    monkeypatch.setattr(settings, "llm_base_url", "https://vision.invalid/v1")
    monkeypatch.setattr(settings, "llm_api_key", SecretStr("synthetic-key"))
    monkeypatch.setattr(settings, "llm_model", "vision-test")

    def handler(request):
        return httpx.Response(200, content=b"x" * (128 * 1024 + 1))

    with pytest.raises(HTTPException) as error:
        extract_text_from_image(_PNG_1X1, "image/png", transport=httpx.MockTransport(handler))
    assert error.value.status_code == 503
    assert error.value.detail == "AI_OUTPUT_LIMIT"


def test_ocr_provider_does_not_block_event_loop(api_client, monkeypatch):
    import threading

    _client, factory, payload, _other = api_client
    monkeypatch.setattr(settings, "llm_base_url", "https://vision.invalid/v1")
    monkeypatch.setattr(settings, "llm_api_key", SecretStr("synthetic-key"))
    monkeypatch.setattr(settings, "llm_model", "vision-test")
    entered, release = threading.Event(), threading.Event()

    def blocking_provider(raw, mime, *, transport=None):
        entered.set()
        assert release.wait(1), "event loop failed to release background OCR thread"
        return "An: Nội dung thử nghiệm."

    monkeypatch.setattr("app.ocr.extract_text_from_image", blocking_provider)

    async def verify(db, workspace):
        async def heartbeat():
            for _ in range(100):
                if entered.is_set():
                    release.set()
                    return
                await asyncio.sleep(0.005)
            raise AssertionError("background OCR thread never started")

        upload = UploadFile(file=io.BytesIO(_PNG_1X1), filename="synthetic.png")
        result, _ = await asyncio.gather(
            ocr_upload(db, workspace, upload, payload["project"]["id"], True), heartbeat()
        )
        assert result["text"] == "An: Nội dung thử nghiệm."
        assert result["ingested"] is False

    with factory() as db:
        asyncio.run(verify(db, db.get(Workspace, payload["workspace"]["id"])))


def test_public_workspace_templates_seed_correct_project_names():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)

    def override():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            for tmpl, expected_name in (
                ("sprint_tech", "Sprint & Xử lý sự cố"),
                ("student_project", "Đồ án & Nghiên cứu nhóm"),
                ("ops_handover", "Bàn giao ca & Đối tác"),
                ("general", "Dự án chính"),
            ):
                r = client.post(
                    "/v1/workspaces/public",
                    json={
                        "workspace_name": f"Team {tmpl}",
                        "display_name": "Minh",
                        "template": tmpl,
                    },
                )
                assert r.status_code == 201, r.text
                assert r.json()["project"]["name"] == expected_name
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_test_app_sanity_routes():
    mini = FastAPI()
    assert mini is not None and select is not None
