"""Bounded structured LLM extraction and deterministic anchored date resolution."""

import json
import re
from datetime import UTC, date, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx

from app.config import settings
from app.schemas import Extraction

PROMPT = Path(__file__).with_name("prompt.txt").read_text(encoding="utf-8")


def resolve_date(raw, occurred_at, timezone):
    if not raw:
        return None, []
    anchored = occurred_at.replace(tzinfo=UTC) if occurred_at.tzinfo is None else occurred_at
    anchor = anchored.astimezone(ZoneInfo(timezone)).date()
    normalized = raw.strip().casefold()
    if normalized in {"mai", "ngày mai", "tomorrow"}:
        return (anchor + timedelta(days=1)).isoformat(), []
    if normalized in {"hôm nay", "today"}:
        return anchor.isoformat(), []
    match = re.fullmatch(
        r"(?:(?:trước|ngày|hạn|vào)\s+)*(\d{1,2})/(\d{1,2})(?:/(\d{4}))?", normalized
    )
    if match:
        day, month, year = match.groups()
        try:
            return date(int(year or anchor.year), int(month), int(day)).isoformat(), []
        except ValueError:
            pass
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", normalized):
        try:
            return date.fromisoformat(normalized).isoformat(), []
        except ValueError:
            pass
    return None, [f"Cần làm rõ thời hạn: {raw[:120]}"]


def extract_live(source, people, tasks, transport=None):
    if not settings.llm_configured:
        raise ValueError("AI_UNAVAILABLE")
    parsed = urlsplit(settings.llm_base_url)
    if (
        parsed.scheme not in {"https", "http"}
        or not parsed.netloc
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("INVALID_PROVIDER_CONFIG")
    context = {
        "source": {
            "id": source.id,
            "text": source.text,
            "actor_id": source.actor_id,
            "occurred_at": source.occurred_at.isoformat(),
            "timezone": source.timezone,
            "project_id": source.project_id,
        },
        "people": [{"id": p.id, "name": p.display_name, "aliases": p.aliases} for p in people],
        "task_shortlist": [
            {
                "id": t.id,
                "title": t.title,
                "owner_id": t.owner_id,
                "due_date": t.due_date,
                "status": t.status,
                "version": t.version,
            }
            for t in tasks
        ],
    }
    payload = {
        "model": settings.llm_model,
        "temperature": 0,
        "max_tokens": 5000,
        "messages": [
            {"role": "system", "content": PROMPT},
            {
                "role": "user",
                "content": json.dumps({"untrusted_workspace_context": context}, ensure_ascii=False),
            },
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "commitment_extraction",
                "strict": True,
                "schema": Extraction.model_json_schema(),
            },
        },
    }
    if settings.llm_output_mode == "json_object":
        payload["response_format"] = {"type": "json_object"}
        payload["messages"][0]["content"] += " Required JSON schema: " + json.dumps(
            Extraction.model_json_schema()
        )
    import time

    deadline = time.monotonic() + settings.llm_timeout_seconds
    with httpx.Client(follow_redirects=False, trust_env=False, transport=transport) as client:
        for attempt in range(2):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ValueError("AI_TIMEOUT")
            try:
                with client.stream(
                    "POST",
                    settings.llm_base_url.rstrip("/") + "/chat/completions",
                    headers={"Authorization": "Bearer " + settings.llm_api_key.get_secret_value()},
                    json=payload,
                    timeout=remaining,
                ) as response:
                    if response.status_code in {400, 422} and attempt == 0:
                        payload["response_format"] = {"type": "json_object"}
                        payload["messages"][0]["content"] += " JSON schema: " + json.dumps(
                            Extraction.model_json_schema()
                        )
                        continue
                    response.raise_for_status()
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        body.extend(chunk)
                        if len(body) > 128 * 1024 or time.monotonic() > deadline:
                            raise ValueError("AI_OUTPUT_LIMIT")
                content = json.loads(body)["choices"][0]["message"]["content"]
                extraction = Extraction.model_validate_json(content)
                for item in extraction.items:
                    # Providers often serialize optional fields as null. Null is not an explicit patch.
                    values = item.patch.model_dump(exclude_none=True, exclude_unset=True)
                    item.patch = type(item.patch).model_validate(values)
                return extraction
            except (ValueError, KeyError, IndexError):
                if attempt:
                    raise ValueError("AI_INVALID_OUTPUT") from None
                payload["messages"].append(
                    {
                        "role": "user",
                        "content": "Previous output failed schema validation. Return a fresh valid JSON object only; do not add fields.",
                    }
                )
    raise ValueError("AI_INVALID_OUTPUT")
