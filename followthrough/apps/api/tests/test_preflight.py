"""Preflight must never claim external success or expose secret values."""

from pydantic import SecretStr

from app import preflight


def test_missing_database_is_safe_and_never_implies_live_success(monkeypatch):
    def unavailable():
        raise RuntimeError("private database connection detail")

    monkeypatch.setattr(preflight, "SessionLocal", unavailable)
    monkeypatch.setattr(preflight.settings, "llm_base_url", "")
    monkeypatch.setattr(preflight.settings, "app_secret", SecretStr(""))
    report = preflight.inspect()
    assert report["database"] is False
    assert report["local_prerequisites_ready"] is False
    assert report["live_release_prerequisites_ready"] is False
    assert report["external_requests_sent"] == 0
    assert report["llm_connectivity"] == "NOT_TESTED"
    assert "private database connection detail" not in str(report)


def test_configured_secrets_report_presence_only(monkeypatch):
    monkeypatch.setattr(preflight.settings, "llm_base_url", "https://provider.invalid/v1")
    monkeypatch.setattr(
        preflight.settings, "llm_api_key", SecretStr("synthetic-secret-never-display")
    )
    monkeypatch.setattr(preflight.settings, "llm_model", "synthetic-model")
    monkeypatch.setenv("SLACK_SIGNING_SECRET", "synthetic-slack-secret")
    monkeypatch.setenv("SLACK_BOT_TOKEN", "synthetic-slack-token")
    monkeypatch.setenv("TRELLO_API_KEY", "synthetic-trello-key")
    monkeypatch.setenv("TRELLO_TOKEN", "synthetic-trello-token")
    report = preflight.inspect()
    assert report["llm_configured"] and report["slack_configured"] and report["trello_configured"]
    assert report["external_integration_success"] == "NOT_TESTED"
    assert report["public_reachability"] == "NOT_TESTED"
    assert report["external_requests_sent"] == 0
    assert "synthetic-secret-never-display" not in str(report)
    assert "synthetic-slack-token" not in str(report)
