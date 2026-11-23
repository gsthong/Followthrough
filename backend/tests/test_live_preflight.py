"""No external calls: verify owner opt-in and honest live acceptance statuses."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.config import settings

SPEC = importlib.util.spec_from_file_location(
    "live_preflight", Path(__file__).resolve().parents[2] / "scripts/check_live_ai.py"
)
PREFLIGHT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PREFLIGHT)


def configure(monkeypatch, enabled):
    from pydantic import SecretStr

    monkeypatch.setattr(settings, "llm_base_url", "https://provider.invalid/v1" if enabled else "")
    monkeypatch.setattr(settings, "llm_model", "synthetic-test-model" if enabled else "")
    monkeypatch.setattr(
        settings, "llm_api_key", SecretStr("synthetic-not-a-real-key" if enabled else "")
    )


async def test_default_preflight_never_calls_model_even_when_configured(monkeypatch, capsys):
    configure(monkeypatch, True)
    monkeypatch.setattr("sys.argv", ["check_live_ai.py"])
    fake = AsyncMock(side_effect=AssertionError("Unauthorized call"))
    monkeypatch.setattr("app.services.analysis.analyze", fake)
    assert await PREFLIGHT.main() == 0
    fake.assert_not_awaited()
    assert '"live_requests": "NOT_RUN"' in capsys.readouterr().out


async def test_explicit_opt_in_without_config_does_not_call(monkeypatch):
    configure(monkeypatch, False)
    monkeypatch.setattr("sys.argv", ["check_live_ai.py", "--allow-live"])
    fake = AsyncMock(side_effect=AssertionError("Missing credentials must not call"))
    monkeypatch.setattr("app.services.analysis.analyze", fake)
    assert await PREFLIGHT.main() == 2
    fake.assert_not_awaited()


async def test_fallback_is_not_live_acceptance_success(monkeypatch):
    configure(monkeypatch, True)
    monkeypatch.setattr("sys.argv", ["check_live_ai.py", "--allow-live"])
    fake = AsyncMock(
        return_value=SimpleNamespace(
            model_status="RULE_ONLY_FALLBACK", verdict="HIGH_CONCERN", evidence=[], messages=[]
        )
    )
    monkeypatch.setattr("app.services.analysis.analyze", fake)
    assert await PREFLIGHT.main() == 1
    assert fake.await_count == 3
    assert all(call.kwargs["source_type"] == "DEMO_CASE" for call in fake.await_args_list)


async def test_grounded_live_expected_bands_succeed_with_test_double(monkeypatch):
    configure(monkeypatch, True)
    monkeypatch.setattr("sys.argv", ["check_live_ai.py", "--allow-live"])
    fake = AsyncMock(
        side_effect=[
            SimpleNamespace(model_status="LIVE_AI", verdict=verdict, evidence=[], messages=[])
            for verdict in ["HIGH_CONCERN", "LOW_OBSERVED_RISK", "INSUFFICIENT_EVIDENCE"]
        ]
    )
    monkeypatch.setattr("app.services.analysis.analyze", fake)
    assert await PREFLIGHT.main() == 0
    assert fake.await_count == 3
