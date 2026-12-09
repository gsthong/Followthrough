"""Tests for keyless local OSS providers, LLM failover, and trailing-time Vietnamese dates."""

from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest
from pydantic import SecretStr

from app.assistant import model_answer
from app.config import Settings, is_local_provider_url, settings
from app.extraction import extract_live, resolve_date, suggest_date_options
from app.ocr import extract_text_from_image
from app.retrieval import embed_text


@pytest.mark.parametrize(
    "url,expected",
    [
        ("http://ollama:11434/v1", True),
        ("http://127.0.0.1:11434/v1", True),
        ("http://localhost:8000/v1", True),
        ("http://[::1]:11434/v1", True),
        ("http://vllm:8000/v1", True),
        ("http://host.docker.internal:11434/v1", True),
        ("https://api.openai.com/v1", False),
        ("https://provider.invalid/v1", False),
        ("http://user:pass@localhost:11434/v1", False),
        ("http://localhost:11434/v1?x=1", False),
        ("ftp://localhost:11434/v1", False),
        ("", False),
    ],
)
def test_is_local_provider_url(url, expected):
    assert is_local_provider_url(url) is expected


def test_keyless_local_oss_settings_flags():
    local_ok = Settings(
        _env_file=None,
        llm_base_url="http://ollama:11434/v1",
        llm_api_key=SecretStr(""),
        llm_model="qwen2.5:7b",
        embedding_model="nomic-embed-text",
    )
    assert local_ok.llm_configured is True
    assert local_ok.embedding_configured is True

    local_no_model = Settings(
        _env_file=None,
        llm_base_url="http://ollama:11434/v1",
        llm_api_key=SecretStr(""),
        llm_model="",
        embedding_model="",
    )
    assert local_no_model.llm_configured is False
    assert local_no_model.embedding_configured is False

    remote_no_key = Settings(
        _env_file=None,
        llm_base_url="https://api.openai.com/v1",
        llm_api_key=SecretStr(""),
        llm_model="gpt-4o-mini",
        embedding_model="text-embedding-3-small",
    )
    assert remote_no_key.llm_configured is False
    assert remote_no_key.embedding_configured is False

    fallback_local = Settings(
        _env_file=None,
        llm_fallback_base_url="http://127.0.0.1:11434/v1",
        llm_fallback_api_key=SecretStr(""),
        llm_fallback_model="qwen2.5:7b",
    )
    assert fallback_local.llm_fallback_configured is True


def _sample_source():
    return SimpleNamespace(
        id="src-1",
        text="An làm tài liệu API trước thứ 5 13h00 nhé",
        actor_id=None,
        occurred_at=datetime(2026, 12, 1, 3, tzinfo=UTC),
        timezone="Asia/Ho_Chi_Minh",
        project_id="proj-1",
    )


def test_keyless_local_providers_omit_authorization_header(monkeypatch):
    monkeypatch.setattr(settings, "llm_base_url", "http://ollama:11434/v1")
    monkeypatch.setattr(settings, "llm_api_key", SecretStr(""))
    monkeypatch.setattr(settings, "llm_model", "qwen2.5:7b")
    monkeypatch.setattr(settings, "llm_output_mode", "json_object")
    monkeypatch.setattr(settings, "embedding_base_url", "")
    monkeypatch.setattr(settings, "embedding_api_key", SecretStr(""))
    monkeypatch.setattr(settings, "embedding_model", "nomic-embed-text")

    seen_auth: list[str | None] = []

    def handler(request):
        seen_auth.append(request.headers.get("authorization"))
        if request.url.path.endswith("/embeddings"):
            return httpx.Response(200, json={"data": [{"embedding": [3.0, 4.0]}]})
        if b"image_url" in request.content:
            return httpx.Response(
                200, json={"choices": [{"message": {"content": "An: Xong slide rồi"}}]}
            )
        if b"untrusted_question" in request.content:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": '{"answer":"Không có task quá hạn.","citations":[],"unknowns":[]}'
                            }
                        }
                    ]
                },
            )
        return httpx.Response(
            200, json={"choices": [{"message": {"content": '{"items":[],"decisions":[],"ignored":1}'}}]}
        )

    transport = httpx.MockTransport(handler)
    extract_live(_sample_source(), [], [], transport=transport)
    vec = embed_text("tài liệu API", transport=transport)
    ans = model_answer("Có task nào quá hạn không?", {"tasks": [], "evidence": []}, transport=transport)
    ocr_text = extract_text_from_image(b"\x89PNG\r\n\x1a\nfake", "image/png", transport=transport)

    assert vec == pytest.approx([0.6, 0.8])
    assert ans.answer == "Không có task quá hạn."
    assert ocr_text == "An: Xong slide rồi"
    assert len(seen_auth) == 4
    assert all(header is None for header in seen_auth)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("thứ 5 13h00", "2026-12-03"),
        ("thứ năm lúc 13h", "2026-12-03"),
        ("29/11 17:00", "2026-11-29"),
        ("ngày mai lúc 14h30", "2026-12-03"),
        ("T6 9h30 sáng", "2026-12-04"),
        ("2026-12-05 18:00", "2026-12-05"),
        ("hôm nay 17g30", "2026-12-02"),
        ("cuối tuần 17h", None),
    ],
)
def test_resolve_date_trailing_time_phrases(raw, expected):
    # Anchor: Wednesday 2026-12-02 10:00 Asia/Ho_Chi_Minh
    anchor = datetime(2026, 12, 2, 3, tzinfo=UTC)
    resolved, unknowns = resolve_date(raw, anchor, "Asia/Ho_Chi_Minh")
    assert resolved == expected
    assert bool(unknowns) == (expected is None)


def test_ambiguous_trailing_time_still_generates_date_options():
    anchor = datetime(2026, 12, 2, 3, tzinfo=UTC)
    opts = suggest_date_options("cuối tuần 17h", anchor, "Asia/Ho_Chi_Minh")
    assert [opt["due_date"] for opt in opts] == ["2026-12-05", "2026-12-06"]


def test_extraction_and_assistant_failover_to_fallback_provider(monkeypatch):
    monkeypatch.setattr(settings, "llm_base_url", "https://primary.invalid/v1")
    monkeypatch.setattr(settings, "llm_api_key", SecretStr("primary-key"))
    monkeypatch.setattr(settings, "llm_model", "primary-model")
    monkeypatch.setattr(settings, "llm_output_mode", "json_schema")
    monkeypatch.setattr(settings, "llm_fallback_base_url", "http://ollama:11434/v1")
    monkeypatch.setattr(settings, "llm_fallback_api_key", SecretStr(""))
    monkeypatch.setattr(settings, "llm_fallback_model", "qwen2.5:7b")
    monkeypatch.setattr(settings, "llm_fallback_output_mode", "json_object")

    hosts_called: list[str] = []

    def handler(request):
        hosts_called.append(request.url.host)
        if request.url.host == "primary.invalid":
            return httpx.Response(503, json={"error": "upstream overloaded"})
        assert request.headers.get("authorization") is None
        if b"untrusted_question" in request.content:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": '{"answer":"Chưa có công việc nào.","citations":[],"unknowns":[]}'
                            }
                        }
                    ]
                },
            )
        return httpx.Response(
            200, json={"choices": [{"message": {"content": '{"items":[],"decisions":[],"ignored":1}'}}]}
        )

    transport = httpx.MockTransport(handler)
    ext = extract_live(_sample_source(), [], [], transport=transport)
    ans = model_answer("Có gì mới không?", {"tasks": [], "evidence": []}, transport=transport)
    assert ext.ignored == 1
    assert ans.answer == "Chưa có công việc nào."
    assert hosts_called == ["primary.invalid", "ollama", "primary.invalid", "ollama"]
