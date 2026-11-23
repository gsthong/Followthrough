"""In-process HTTP security tests; all supplied material is synthetic."""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import settings
from app.main import app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_minute", 1000)
    with TestClient(app, raise_server_exceptions=False) as instance:
        middleware = app.middleware_stack
        while middleware is not None:
            if hasattr(middleware, "requests"):
                middleware.requests.clear()
            middleware = getattr(middleware, "app", None)
        yield instance


def png():
    buffer = io.BytesIO()
    Image.new("RGB", (32, 32), "white").save(buffer, "PNG")
    return buffer.getvalue()


def test_health_ready_metadata(client):
    assert client.get("/health").json() == {"status": "ok"}
    result = client.get("/api/v1/ready").json()
    assert set(result) == {
        "status",
        "llm_configured",
        "ocr_available",
        "model_status",
        "provider_label",
    }
    assert result["model_status"] == "RULE_ONLY_FALLBACK"


def test_demo_routes_no_signin(client):
    cases = client.get("/api/v1/demo-cases").json()["cases"]
    assert len(cases) >= 3
    assert all(c["synthetic"] and "text" not in c for c in cases)
    assert client.get("/api/v1/demo-cases/" + cases[0]["id"]).json()["text"]
    assert client.get("/api/v1/demo-cases/absent").status_code == 404


@pytest.mark.parametrize("payload", [{"text": "hi"}, {"text": "hi", "consent_to_process": False}])
def test_normalization_requires_consent(client, payload):
    assert client.post("/api/v1/conversations/normalize", json=payload).status_code in {403, 422}


@pytest.mark.parametrize(
    "payload",
    [
        {"text": "private", "consent_to_process": False},
        {"text": "", "consent_to_process": True},
        {"text": "x" * 20001, "consent_to_process": True},
    ],
)
def test_analysis_validation_safe(client, payload):
    response = client.post("/api/v1/analysis", json=payload)
    assert response.status_code in {403, 422}
    assert set(response.json()["error"]) == {"code", "message", "request_id", "retryable"}
    assert "private" not in response.text
    assert response.headers["cache-control"] == "no-store"


def test_analysis_grounded_response_and_no_raw_logs(client, caplog):
    marker = "SYNTHETIC_PRIVATE_OTP_123456"
    response = client.post(
        "/api/v1/analysis",
        json={"text": "Người khác: Gửi mã OTP cho tôi " + marker, "consent_to_process": True},
    )
    assert response.status_code == 200
    assert response.json()["verdict"] == "HIGH_CONCERN"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert marker not in caplog.text


def test_request_size_limit(client):
    response = client.post(
        "/api/v1/analysis", content=b"x" * 131073, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 413
    assert response.headers["cache-control"] == "no-store"


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_minute", 1)
    response = client.post("/api/v1/feedback", json={"case_id": "test", "helpful": True})
    assert response.status_code == 200
    assert (
        client.post(
            "/api/v1/feedback",
            json={"case_id": "test", "helpful": True},
            headers={"X-Forwarded-For": "203.0.113.99"},
        ).status_code
        == 429
    )


def test_feedback_not_stored(client):
    assert client.post(
        "/api/v1/feedback", json={"case_id": "synthetic", "helpful": True}
    ).json() == {"accepted": True, "stored": False}
    assert (
        client.post(
            "/api/v1/feedback", json={"case_id": "synthetic", "helpful": True, "text": "private"}
        ).status_code
        == 422
    )


def test_cors_allowlist(client):
    response = client.options(
        "/api/v1/analysis",
        headers={"Origin": "https://untrusted.invalid", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in response.headers


def test_ocr_manual_fallback(client, monkeypatch):
    monkeypatch.setattr("app.services.images.shutil.which", lambda _: None)
    response = client.post(
        "/api/v1/ocr/extract",
        files=[("files", ("private.png", png(), "image/png"))],
        data={"consent_to_process": "true"},
    )
    assert response.status_code == 200
    assert response.json()["items"][0]["status"] == "MANUAL_REQUIRED"
    assert response.json()["text"] == ""
    assert "private.png" not in response.text


def test_ocr_requires_consent(client):
    assert (
        client.post(
            "/api/v1/ocr/extract", files=[("files", ("a.png", png(), "image/png"))]
        ).status_code
        == 403
    )


@pytest.mark.parametrize(
    "data,mime",
    [
        (b"not image", "image/png"),
        (b"<svg/>", "image/png"),
        (b"x" * (5 * 1024 * 1024 + 1), "image/png"),
    ],
)
def test_invalid_or_oversize_image(client, data, mime):
    assert client.post(
        "/api/v1/qr/decode", files={"file": ("fake.png", data, mime)}
    ).status_code in {413, 415}


def test_file_count_limit(client):
    files = [("files", (f"{i}.png", png(), "image/png")) for i in range(6)]
    assert (
        client.post(
            "/api/v1/ocr/extract", files=files, data={"consent_to_process": "true"}
        ).status_code
        == 400
    )


def test_no_qr_safe_error(client):
    response = client.post("/api/v1/qr/decode", files={"file": ("blank.png", png(), "image/png")})
    assert response.status_code == 422
    assert "Traceback" not in response.text


@pytest.mark.parametrize("method,path", [("GET", "/absent"), ("DELETE", "/api/v1/analysis")])
def test_framework_errors_use_stable_envelope(client, method, path):
    response = client.request(method, path)
    assert response.status_code in {404, 405}
    assert set(response.json()) == {"error"}
    assert response.headers["cache-control"] == "no-store"


def test_malformed_multipart_uses_stable_error(client):
    response = client.post(
        "/api/v1/ocr/extract", content=b"broken", headers={"Content-Type": "multipart/form-data"}
    )
    assert response.status_code == 400
    assert set(response.json()) == {"error"}


def test_malformed_payment_url_controlled(client):
    response = client.post("/api/v1/payment-intent/check", json={"qr_payload": "http://["})
    assert response.status_code == 200
    assert response.json()["overall_state"] == "INSUFFICIENT_INFORMATION"
