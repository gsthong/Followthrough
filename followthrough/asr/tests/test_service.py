"""Local synthetic HTTP tests; model smoke is separate and explicitly real."""

import asyncio

import pytest
from fastapi.testclient import TestClient

import app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("LOCAL_ASR_API_KEY", "synthetic-local-only")
    monkeypatch.setenv("LOCAL_ASR_MODEL", "tiny")
    app.active = False
    with TestClient(app.app, raise_server_exceptions=False) as client:
        yield client


def test_auth_and_health(client):
    assert client.get("/health").json()["device"] == "cpu"
    assert client.post("/v1/audio/transcriptions").status_code == 401


def test_model_selection_and_size_bounds(client):
    response = client.post(
        "/v1/audio/transcriptions",
        headers={"Authorization": "Bearer synthetic-local-only"},
        files={"file": ("private.wav", b"fake", "audio/wav")},
        data={"model": "other"},
    )
    assert response.status_code == 422
    response = client.post(
        "/v1/audio/transcriptions",
        headers={"Authorization": "Bearer synthetic-local-only"},
        files={"file": ("private.wav", b"x" * (app.MAX_BYTES + 1), "audio/wav")},
        data={"model": "tiny"},
    )
    assert response.status_code == 413
    assert "private.wav" not in response.text


def test_successful_worker_result_and_busy(client, monkeypatch):
    async def fake(data, language):
        assert data == b"synthetic" and language == "vi"
        return {"text": "Nội dung thử nghiệm.", "language": "vi"}

    monkeypatch.setattr(app, "run_worker", fake)
    response = client.post(
        "/v1/audio/transcriptions",
        headers={"Authorization": "Bearer synthetic-local-only"},
        files={"file": ("private.wav", b"synthetic", "audio/wav")},
        data={"model": "tiny", "language": "vi"},
    )
    assert response.status_code == 200
    assert response.json() == {"text": "Nội dung thử nghiệm.", "language": "vi"}
    app.active = True
    assert (
        client.post(
            "/v1/audio/transcriptions", headers={"Authorization": "Bearer synthetic-local-only"}
        ).status_code
        == 429
    )
    app.active = False


def test_worker_tempfile_cleanup_on_failure(monkeypatch):
    from pathlib import Path

    paths = []

    async def fail(*args, **kwargs):
        paths.append(Path(args[3]).parent)
        raise OSError("synthetic failure")

    monkeypatch.setattr(app.asyncio, "create_subprocess_exec", fail)
    with pytest.raises(OSError):
        asyncio.run(app.run_worker(b"synthetic", None))
    assert paths and all(not path.exists() for path in paths)


def test_preload_rejects_disallowed_model(tmp_path):
    import preload

    with pytest.raises(ValueError, match="Unsupported ASR model"):
        preload.preload_model("large-v3", cache_dir=tmp_path)
    assert preload.main(["arbitrary/repo-id"]) == 2
