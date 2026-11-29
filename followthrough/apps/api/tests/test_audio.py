"""Offline audio adapter tests; no live ASR authorization or calls."""

import asyncio
import io
import wave

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.audio import MAX_AUDIO_BYTES, ASRConfig, audio_type, router, transcribe_audio
from app.auth import create_demo
from app.db import Base, get_db


def wav():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(8000)
        audio.writeframes(b"\x00\x00" * 80)
    return buffer.getvalue()


@pytest.fixture
def runtime(monkeypatch):
    for name in ("ASR_BASE_URL", "ASR_API_KEY", "ASR_MODEL"):
        monkeypatch.delenv(name, raising=False)
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        payload = create_demo(db)

    def database():
        with factory() as db:
            yield db

    application = FastAPI()
    application.include_router(router)
    application.dependency_overrides[get_db] = database
    with TestClient(application) as client:
        client.headers["Authorization"] = "Bearer " + payload["token"]
        yield client, payload
    engine.dispose()


def test_asr_status_auth_and_missing_config_honest_fallback(runtime):
    client, payload = runtime
    response = client.get("/v1/audio/status")
    assert response.json() == {
        "configured": False,
        "max_bytes": 15728640,
        "model_status": "UNAVAILABLE",
    }
    assert client.get("/v1/audio/status", headers={"Authorization": "invalid"}).status_code == 401
    response = client.post(
        "/v1/meetings/audio",
        files={"file": ("private.wav", wav(), "audio/wav")},
        data={
            "project_id": payload["project"]["id"],
            "recording_consent": "true",
            "processing_consent": "true",
        },
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "ASR_SETUP_REQUIRED"
    assert "private.wav" not in response.text


def test_recording_and_processing_consent_required(runtime):
    client, payload = runtime
    for recording, processing in [("false", "true"), ("true", "false")]:
        response = client.post(
            "/v1/meetings/audio",
            files={"file": ("a.wav", wav(), "audio/wav")},
            data={
                "project_id": payload["project"]["id"],
                "recording_consent": recording,
                "processing_consent": processing,
            },
        )
        assert response.status_code == 403


def test_real_magic_checks_and_payload_bounds_without_network():
    assert audio_type(wav()) == ("audio.wav", "audio/wav")
    assert audio_type(b"OggS" + b"\x00" * 20 + b"OpusHead") == ("voice.ogg", "audio/ogg")
    assert audio_type(b"ID3\x04\x00\x00\x00\x00\x00\x00payload")[1] == "audio/mpeg"
    assert audio_type(b"\x00\x00\x00\x18ftypM4A \x00\x00\x00\x00")[1] == "audio/mp4"
    assert audio_type(b"\x1a\x45\xdf\xa3\x42\x82webm")[1] == "audio/webm"
    config = ASRConfig("https://asr.invalid/v1", "synthetic-test-key", "test-asr")
    for data, status in [(b"<svg>not audio</svg>", 415), (b"x" * (MAX_AUDIO_BYTES + 1), 413)]:
        with pytest.raises(HTTPException) as error:
            asyncio.run(transcribe_audio(data, config))
        assert error.value.status_code == status


def test_mocked_asr_returns_reviewable_text_without_ingestion():
    calls = []

    def handler(request):
        calls.append(request)
        assert request.url == "https://asr.invalid/v1/audio/transcriptions"
        assert request.headers["authorization"] == "Bearer synthetic-test-key"
        assert b'filename="audio.wav"' in request.content
        return httpx.Response(200, json={"text": "  An nhận làm tài liệu.  ", "language": "vi"})

    result = asyncio.run(
        transcribe_audio(
            wav(),
            ASRConfig("https://asr.invalid/v1", "synthetic-test-key", "test-asr"),
            transport=httpx.MockTransport(handler),
        )
    )
    assert result.model_dump() == {
        "text": "An nhận làm tài liệu.",
        "language": "vi",
        "model_status": "LIVE_ASR",
        "ingested": False,
    }
    assert len(calls) == 1


def test_provider_timeout_invalid_output_and_output_limit_are_safe():
    config = ASRConfig("https://asr.invalid/v1", "synthetic-test-key", "test-asr")

    def timeout(request):
        raise httpx.ReadTimeout("synthetic-sensitive-provider-detail")

    for handler, expected in [
        (timeout, "ASR_TIMEOUT"),
        (lambda r: httpx.Response(200, json={"text": ""}), "ASR_RESPONSE_INVALID"),
        (lambda r: httpx.Response(200, content=b"x" * (1024 * 1024 + 1)), "ASR_OUTPUT_LIMIT"),
    ]:
        with pytest.raises(HTTPException) as error:
            asyncio.run(transcribe_audio(wav(), config, transport=httpx.MockTransport(handler)))
        assert error.value.detail == expected
        assert "synthetic-sensitive" not in str(error.value)
