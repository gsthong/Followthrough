"""Release context bound keeps current source, never calls a real provider."""

import json
from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
from pydantic import SecretStr

from app.config import settings
from app.extraction import extract_live


def test_context_budget_bounds_history_and_people_without_mutating_memory(monkeypatch):
    for key, value in {
        "llm_base_url": "https://provider.invalid/v1",
        "llm_api_key": SecretStr("synthetic-only"),
        "llm_model": "synthetic",
        "llm_output_mode": "json_object",
    }.items():
        monkeypatch.setattr(settings, key, value)
    source = SimpleNamespace(
        id="source-test",
        text="An nhận làm việc theo nguồn hiện tại.",
        actor_id="an",
        occurred_at=datetime(2026, 11, 30, tzinfo=UTC),
        timezone="Asia/Ho_Chi_Minh",
        project_id="project",
    )
    people = [
        SimpleNamespace(id=str(i), display_name="Người " + str(i), aliases=["alias" * 100])
        for i in range(500)
    ]
    memory = {
        "sources": [{"text": "x" * 1600} for _ in range(10)],
        "task_history": [{"before": {"description": "x" * 10000}} for _ in range(30)],
    }

    def handler(request):
        data = json.loads(request.content)
        context = json.loads(data["messages"][1]["content"])["untrusted_workspace_context"]
        assert context["source"]["text"] == source.text
        assert len(context["people"]) <= 100
        assert len(json.dumps(context, ensure_ascii=False).encode()) <= 64 * 1024
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"items":[],"decisions":[],"ignored":1}'}}]},
        )

    extract_live(source, people, [], transport=httpx.MockTransport(handler), memory=memory)
    assert len(memory["task_history"]) == 30 and len(memory["sources"]) == 10
