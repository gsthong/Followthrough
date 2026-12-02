"""Bounded structured LLM extraction and deterministic anchored date resolution."""

import json
import re
import time
from datetime import UTC, date, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx

from app.config import settings
from app.schemas import Extraction

PROMPT = Path(__file__).with_name("prompt.txt").read_text(encoding="utf-8")

_WEEKDAY_MAP = {
    "hai": 0,
    "2": 0,
    "ba": 1,
    "3": 1,
    "tư": 2,
    "4": 2,
    "năm": 3,
    "5": 3,
    "sáu": 4,
    "6": 4,
    "bảy": 5,
    "7": 5,
    "chủ nhật": 6,
    "cn": 6,
}

_TRIVIAL_ACK_RE = re.compile(
    r"^\s*(?:ok(?:ay|ie)?|vâng|dạ|ừ|ờ|cảm ơn|thanks|thank you|đã nhận|rõ rồi|nhận thông tin|hello|hi|xin chào|chào buổi sáng)"
    r"(?:[\s,!.]*(?:ok(?:ay|ie)?|vâng|dạ|ừ|ờ|cảm ơn|thanks|thank you|đã nhận|rõ rồi|nhận thông tin|nhé|nha|ạ|bạn|anh|chị|em|mọi người|ơi))*[.!?\s]*$",
    re.IGNORECASE,
)

_SHARED_CLIENT: httpx.Client | None = None


def _http_client(transport=None) -> tuple[httpx.Client, bool]:
    global _SHARED_CLIENT
    if transport is not None:
        return httpx.Client(follow_redirects=False, trust_env=False, transport=transport), True
    if _SHARED_CLIENT is None or _SHARED_CLIENT.is_closed:
        _SHARED_CLIENT = httpx.Client(follow_redirects=False, trust_env=False)
    return _SHARED_CLIENT, False


def is_trivial_chitchat(text: str) -> bool:
    stripped = text.strip()
    if not stripped or len(stripped) > 40 or "\n" in stripped:
        return False
    if any(ch.isdigit() for ch in stripped):
        return False
    return bool(_TRIVIAL_ACK_RE.fullmatch(stripped))


def resolve_date(raw, occurred_at, timezone):
    if not raw:
        return None, []
    anchored = occurred_at.replace(tzinfo=UTC) if occurred_at.tzinfo is None else occurred_at
    anchor = anchored.astimezone(ZoneInfo(timezone)).date()
    normalized = re.sub(r"\s+", " ", raw.strip().casefold())
    cleaned = re.sub(r"^(?:trước|ngày|hạn|vào|đến|chậm nhất)\s+", "", normalized)
    if cleaned in {"mai", "ngày mai", "tomorrow"}:
        return (anchor + timedelta(days=1)).isoformat(), []
    if cleaned in {"hôm nay", "today", "trong ngày hôm nay", "chiều nay", "tối nay", "cuối ngày", "cuối ngày hôm nay", "eod"}:
        return anchor.isoformat(), []
    if cleaned in {"ngày mốt", "ngày kia", "mốt", "kia"} or normalized in {"ngày mốt", "ngày kia"}:
        return (anchor + timedelta(days=2)).isoformat(), []
    if cleaned in {"hôm qua", "yesterday"}:
        return (anchor - timedelta(days=1)).isoformat(), []
    in_days = re.fullmatch(r"(?:trong\s+|sau\s+)?(\d{1,2})\s+ngày\s+(?:nữa|tới)", cleaned)
    if in_days:
        days = int(in_days.group(1))
        if 1 <= days <= 60:
            return (anchor + timedelta(days=days)).isoformat(), []
    weekday_match = re.fullmatch(
        r"(?:(?:thứ\s*|t)(hai|2|ba|3|tư|4|năm|5|sáu|6|bảy|7)|(chủ nhật|cn))(?:\s+(?:tuần này|này|tới|tuần tới|tuần sau))?",
        cleaned,
    )
    if weekday_match:
        token = weekday_match.group(1) or weekday_match.group(2)
        target_wd = _WEEKDAY_MAP.get(token)
        if target_wd is not None:
            delta = (target_wd - anchor.weekday()) % 7
            if "tuần tới" in cleaned or "tuần sau" in cleaned:
                delta = 7 - anchor.weekday() + target_wd
            elif delta == 0 and "tới" in cleaned:
                delta = 7
            return (anchor + timedelta(days=delta)).isoformat(), []
    match = re.fullmatch(
        r"(?:(?:trước|ngày|hạn|vào)\s+)*(\d{1,2})/(\d{1,2})(?:/(\d{4}))?", normalized
    )
    if match:
        day, month, year = match.groups()
        try:
            resolved_year = int(year) if year else anchor.year
            candidate = date(resolved_year, int(month), int(day))
            if year is None and (anchor - candidate).days > 180:
                candidate = date(anchor.year + 1, int(month), int(day))
            return candidate.isoformat(), []
        except ValueError:
            pass
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", cleaned):
        try:
            return date.fromisoformat(cleaned).isoformat(), []
        except ValueError:
            pass
    return None, [f"Cần làm rõ thời hạn: {raw[:120]}"]


def extract_live(source, people, tasks, transport=None, memory=None):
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
    if is_trivial_chitchat(source.text):
        return Extraction(items=[], decisions=[], ignored=1)
    context = {
        "source": {
            "id": source.id,
            "text": source.text,
            "actor_id": source.actor_id,
            "occurred_at": source.occurred_at.isoformat(),
            "timezone": source.timezone,
            "project_id": source.project_id,
        },
        "people": [
            {"id": p.id, "name": p.display_name, "aliases": p.aliases} for p in people[:100]
        ],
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
    context["conversation_memory"] = {**(memory or {"sources": [], "task_history": []})}
    context["conversation_memory"]["sources"] = list(
        context["conversation_memory"].get("sources", [])
    )
    context["conversation_memory"]["task_history"] = list(
        context["conversation_memory"].get("task_history", [])
    )
    # Keep current source intact; bound retrieved context to avoid unbounded latency/token cost.
    budget = 64 * 1024
    for section, key in (
        (context["conversation_memory"], "task_history"),
        (context["conversation_memory"], "sources"),
        (context, "task_shortlist"),
        (context, "people"),
    ):
        while (
            section[key]
            and len(json.dumps(context, ensure_ascii=False, default=str).encode()) > budget
        ):
            section[key].pop(0 if key in {"task_history", "sources"} else -1)
    if len(json.dumps(context, ensure_ascii=False, default=str).encode()) > budget:
        raise ValueError("AI_CONTEXT_LIMIT")
    payload = {
        "model": settings.llm_model,
        "temperature": 0,
        "max_tokens": 3000,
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

    deadline = time.monotonic() + settings.llm_timeout_seconds
    client, should_close = _http_client(transport)
    try:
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
    finally:
        if should_close:
            client.close()
    raise ValueError("AI_INVALID_OUTPUT")
