"""Bounded structured LLM extraction and deterministic anchored date resolution."""

import calendar
import json
import re
import time
from datetime import UTC, date, timedelta
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx

from app.chunking import merge_chunk_extractions, split_transcript_chunks
from app.config import auth_headers, settings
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


def _anchor_date(occurred_at, timezone) -> date:
    anchored = occurred_at.replace(tzinfo=UTC) if occurred_at.tzinfo is None else occurred_at
    return anchored.astimezone(ZoneInfo(timezone)).date()


_TIME_PREFIX_RE = re.compile(
    r"^(?:(?:vào|trước|lúc|đến|chậm nhất)\s+)?"
    r"\d{1,2}(?::\d{2}|h\d{0,2}|g\d{0,2})"
    r"(?:\s*(?:am|pm|sáng|trưa|chiều|tối))?"
    r"(?:\s+(?:ngày|vào|trước|lúc))?\s+",
    re.IGNORECASE,
)

_TIME_SUFFIX_RE = re.compile(
    r"\s+(?:(?:vào|lúc|trước|đến|chậm nhất)\s+)?"
    r"\d{1,2}(?::\d{2}|h\d{0,2}|g\d{0,2})"
    r"(?:\s*(?:am|pm|sáng|trưa|chiều|tối))?$",
    re.IGNORECASE,
)


def _strip_time_edges(normalized: str) -> str:
    stripped = _TIME_PREFIX_RE.sub("", normalized).strip()
    return _TIME_SUFFIX_RE.sub("", stripped).strip()


def resolve_date(raw, occurred_at, timezone):
    if not raw:
        return None, []
    anchor = _anchor_date(occurred_at, timezone)
    normalized = re.sub(r"\s+", " ", raw.strip().casefold())
    stripped_time = _strip_time_edges(normalized)
    cleaned = re.sub(r"^(?:trước|ngày|hạn|vào|đến|chậm nhất)\s+", "", stripped_time)
    if cleaned in {"mai", "ngày mai", "tomorrow"}:
        return (anchor + timedelta(days=1)).isoformat(), []
    if cleaned in {
        "hôm nay",
        "today",
        "trong ngày hôm nay",
        "chiều nay",
        "tối nay",
        "cuối ngày",
        "cuối ngày hôm nay",
        "eod",
    }:
        return anchor.isoformat(), []
    if cleaned in {"ngày mốt", "ngày kia", "mốt", "kia"} or stripped_time in {
        "ngày mốt",
        "ngày kia",
    }:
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
        r"(?:(?:trước|ngày|hạn|vào)\s+)*(\d{1,2})/(\d{1,2})(?:/(\d{4}))?", stripped_time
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


_VI_DAY_LABELS = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]


def _format_option(target: date, prefix: str = "") -> dict[str, str]:
    day_name = _VI_DAY_LABELS[target.weekday()]
    label = (
        f"{prefix}{day_name} ({target.strftime('%d/%m')})"
        if prefix
        else f"{day_name} ({target.strftime('%d/%m')})"
    )
    return {"label": label, "due_date": target.isoformat()}


def suggest_date_options(raw, occurred_at, timezone) -> list[dict[str, str]]:
    """Suggest concrete candidate due dates for ambiguous Vietnamese temporal phrases."""
    if not raw:
        return []
    anchor = _anchor_date(occurred_at, timezone)
    normalized = re.sub(r"\s+", " ", raw.strip().casefold())
    stripped_time = _strip_time_edges(normalized)
    cleaned = re.sub(r"^(?:trước|ngày|hạn|vào|đến|chậm nhất)\s+", "", stripped_time)
    week_monday = anchor - timedelta(days=anchor.weekday())
    next_monday = week_monday + timedelta(days=7)

    if cleaned in {"cuối tuần", "cuối tuần này"}:
        sat = week_monday + timedelta(days=5)
        sun = week_monday + timedelta(days=6)
        return [_format_option(d) for d in (sat, sun) if d >= anchor]
    if cleaned in {"cuối tuần sau", "cuối tuần tới"}:
        return [
            _format_option(next_monday + timedelta(days=5)),
            _format_option(next_monday + timedelta(days=6)),
        ]
    if cleaned in {"đầu tuần", "đầu tuần này", "đầu tuần sau", "đầu tuần tới"}:
        base = week_monday if ("tuần này" in cleaned and anchor.weekday() == 0) else next_monday
        return [_format_option(base), _format_option(base + timedelta(days=1))]
    if cleaned in {"giữa tuần", "giữa tuần này", "giữa tuần sau", "giữa tuần tới"}:
        base = (
            next_monday
            if ("sau" in cleaned or "tới" in cleaned or anchor.weekday() > 3)
            else week_monday
        )
        return [
            _format_option(d)
            for d in (base + timedelta(days=2), base + timedelta(days=3))
            if d >= anchor
        ]
    if cleaned in {"tuần sau", "tuần tới"}:
        return [
            _format_option(next_monday, "Đầu tuần sau — "),
            _format_option(next_monday + timedelta(days=4), "Cuối tuần sau — "),
        ]
    if cleaned in {"cuối tháng", "cuối tháng này"}:
        last_day = date(
            anchor.year, anchor.month, calendar.monthrange(anchor.year, anchor.month)[1]
        )
        # Find last Friday <= last_day
        offset_to_fri = (last_day.weekday() - 4) % 7
        last_fri = last_day - timedelta(days=offset_to_fri)
        opts = []
        if last_fri >= anchor and last_fri != last_day:
            opts.append(_format_option(last_fri, "Thứ Sáu cuối tháng — "))
        opts.append(_format_option(last_day, "Ngày cuối tháng — "))
        return opts
    return []


def _validate_provider_url(url: str) -> str:
    parsed = urlsplit(url)
    if (
        parsed.scheme not in {"https", "http"}
        or not parsed.netloc
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("INVALID_PROVIDER_CONFIG")
    return url.rstrip("/")


def _build_extraction_payload(model: str, output_mode: str, base_messages: list[dict]) -> dict:
    schema = Extraction.model_json_schema()
    messages = [dict(msg) for msg in base_messages]
    payload: dict = {
        "model": model,
        "temperature": 0,
        "max_tokens": 3000,
        "messages": messages,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "commitment_extraction",
                "strict": True,
                "schema": schema,
            },
        },
    }
    if output_mode == "json_object":
        payload["response_format"] = {"type": "json_object"}
        messages[0]["content"] += " Required JSON schema: " + json.dumps(schema)
    return payload


def _invoke_extraction_provider(
    base_url: str,
    api_key: str,
    model: str,
    output_mode: str,
    base_messages: list[dict],
    effective_deadline: float,
    transport,
) -> Extraction:
    endpoint = _validate_provider_url(base_url) + "/chat/completions"
    payload = _build_extraction_payload(model, output_mode, base_messages)
    headers = auth_headers(api_key)
    client, should_close = _http_client(transport)
    try:
        for attempt in range(2):
            remaining = effective_deadline - time.monotonic()
            if remaining <= 0:
                raise ValueError("AI_TIMEOUT")
            try:
                with client.stream(
                    "POST",
                    endpoint,
                    headers=headers,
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
                        if len(body) > 128 * 1024 or time.monotonic() > effective_deadline:
                            raise ValueError("AI_OUTPUT_LIMIT")
                content = json.loads(body)["choices"][0]["message"]["content"]
                extraction = Extraction.model_validate_json(content)
                for item in extraction.items:
                    # Providers often serialize optional fields as null. Null is not an explicit patch.
                    values = item.patch.model_dump(exclude_none=True, exclude_unset=True)
                    item.patch = type(item.patch).model_validate(values)
                return extraction
            except httpx.TimeoutException:
                raise ValueError("AI_TIMEOUT") from None
            except httpx.HTTPError:
                raise ValueError("AI_PROVIDER_UNAVAILABLE") from None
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


def _extract_single_chunk(source, people, tasks, *, transport=None, memory=None, deadline=None):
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

    base_messages = [
        {"role": "system", "content": PROMPT},
        {
            "role": "user",
            "content": json.dumps({"untrusted_workspace_context": context}, ensure_ascii=False),
        },
    ]
    effective_deadline = (
        deadline if deadline is not None else (time.monotonic() + settings.llm_timeout_seconds)
    )
    try:
        return _invoke_extraction_provider(
            settings.llm_base_url,
            settings.llm_api_key.get_secret_value(),
            settings.llm_model,
            settings.llm_output_mode,
            base_messages,
            effective_deadline,
            transport,
        )
    except ValueError as exc:
        if (
            str(exc) in {"AI_TIMEOUT", "AI_PROVIDER_UNAVAILABLE"}
            and settings.llm_fallback_configured
            and (effective_deadline - time.monotonic()) > 1.0
        ):
            return _invoke_extraction_provider(
                settings.llm_fallback_base_url,
                settings.llm_fallback_api_key.get_secret_value(),
                settings.llm_fallback_model,
                settings.llm_fallback_output_mode,
                base_messages,
                effective_deadline,
                transport,
            )
        raise


def extract_live(source, people, tasks, transport=None, memory=None):
    if not settings.llm_configured:
        raise ValueError("AI_UNAVAILABLE")
    _validate_provider_url(settings.llm_base_url)
    if is_trivial_chitchat(source.text):
        return Extraction(items=[], decisions=[], ignored=1)

    chunks = split_transcript_chunks(source.text)
    if len(chunks) == 1:
        return _extract_single_chunk(source, people, tasks, transport=transport, memory=memory)

    overall_budget = min(180.0, max(float(settings.llm_timeout_seconds), 30.0 * len(chunks)))
    deadline = time.monotonic() + overall_budget
    chunk_results: list[tuple] = []
    for chunk in chunks:
        chunk_source = SimpleNamespace(
            id=source.id,
            text=chunk.text,
            actor_id=source.actor_id,
            occurred_at=source.occurred_at,
            timezone=source.timezone,
            project_id=source.project_id,
        )
        extracted = _extract_single_chunk(
            chunk_source,
            people,
            tasks,
            transport=transport,
            memory=memory if chunk.index == 0 else {"sources": [], "task_history": []},
            deadline=deadline,
        )
        chunk_results.append((chunk, extracted))
    return merge_chunk_extractions(chunk_results, source.text)
