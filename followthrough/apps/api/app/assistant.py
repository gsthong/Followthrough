"""Read-only scoped workspace Q&A. No tools, mutations or implicit fallback AI."""

import json
import re
import time
import unicodedata
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Literal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from app.auth import current
from app.config import auth_headers, settings
from app.db import (
    Decision,
    Evidence,
    Person,
    Project,
    SourceEvent,
    Task,
    TaskEvent,
    TaskEvidence,
    get_db,
)
from app.retrieval import fold_vi, rank_tasks_for_query
from app.workflow import scoped

router = APIRouter()
# Bounded per-process cost guard; no new infrastructure.

_ask_times = defaultdict(deque)
_ask_lock = Lock()
PROMPT = Path(__file__).with_name("prompt_assistant.txt").read_text(encoding="utf-8")


class AskInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=2000)
    consent_to_process: bool
    project_id: str | None = Field(default=None, max_length=36)

    @field_validator("question")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("blank question")
        return value.strip()


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: str = Field(min_length=1, max_length=36)
    evidence_id: str | None = Field(default=None, max_length=36)


class ModelAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str = Field(min_length=1, max_length=8000)
    citations: list[Citation] = Field(max_length=30)
    unknowns: list[str] = Field(max_length=20)


class AssistantAnswer(ModelAnswer):
    model_status: Literal["LIVE_AI"] = "LIVE_AI"


def retrieve_context(db, workspace, project_id=None, *, question=None):
    if project_id:
        scoped(db, Project, project_id, workspace.id)
    query = select(Task).where(Task.workspace_id == workspace.id)
    if project_id:
        query = query.where(Task.project_id == project_id)
    all_tasks = list(db.scalars(query.order_by(Task.updated_at.desc(), Task.id).limit(200)))
    people_map = {
        person.id: person
        for person in db.scalars(select(Person).where(Person.workspace_id == workspace.id))
    }
    people = {pid: person.display_name for pid, person in people_map.items()}
    tasks = (
        rank_tasks_for_query(
            db, workspace.id, all_tasks, question, people_map, limit=30
        )
        if question and all_tasks
        else all_tasks[:30]
    )
    task_ids = [task.id for task in tasks]
    evidence_rows = (
        db.execute(
            select(TaskEvidence.task_id, Evidence, SourceEvent)
            .join(Evidence, TaskEvidence.evidence_id == Evidence.id)
            .join(SourceEvent, Evidence.source_event_id == SourceEvent.id)
            .where(
                TaskEvidence.task_id.in_(task_ids),
                Evidence.workspace_id == workspace.id,
                SourceEvent.workspace_id == workspace.id,
                Evidence.unavailable.is_(False),
            )
            .order_by(SourceEvent.occurred_at.desc())
            .limit(60)
        ).all()
        if task_ids
        else []
    )
    evidence = []
    valid_pairs = set()
    task_projects = {task.id: task.project_id for task in tasks}
    for task_id, item, source in evidence_rows:
        if (
            source.project_id != task_projects[task_id]
            or source.data.get("removed")
            or source.text[item.char_start : item.char_end] != item.quote
        ):
            continue
        evidence.append(
            {
                "task_id": task_id,
                "evidence_id": item.id,
                "quote": item.quote[:1200],
                "occurred_at": source.occurred_at.isoformat(),
            }
        )
        valid_pairs.add((task_id, item.id))
    events = (
        list(
            db.scalars(
                select(TaskEvent)
                .where(TaskEvent.workspace_id == workspace.id, TaskEvent.task_id.in_(task_ids))
                .order_by(TaskEvent.created_at.desc())
                .limit(60)
            )
        )
        if task_ids
        else []
    )
    decision_query = select(Decision).where(Decision.workspace_id == workspace.id)
    if project_id:
        decision_query = decision_query.where(Decision.project_id == project_id)
    # Only grounded decisions with available retrieved evidence enter model context.
    available_evidence = {e["evidence_id"] for e in evidence}
    decisions = [
        decision
        for decision in db.scalars(decision_query.order_by(Decision.created_at.desc()).limit(10))
        if decision.evidence_ids and set(decision.evidence_ids) <= available_evidence
    ]
    context = {
        "local_date": datetime.now(ZoneInfo(workspace.timezone)).date().isoformat(),
        "timezone": workspace.timezone,
        "bounded_context": True,
        "total_tasks_in_scope": len(all_tasks),
        "retrieved_task_count": len(tasks),
        "tasks": [
            {
                "id": task.id,
                "project_id": task.project_id,
                "title": task.title,
                "description": task.description[:1500],
                "owner": people.get(task.owner_id),
                "status": task.status,
                "due_date": task.due_date,
                "sync_state": task.sync_state,
                "version": task.version,
            }
            for task in tasks
        ],
        "evidence": evidence,
        "history": [
            {
                "task_id": event.task_id,
                "operation": event.operation,
                "before": event.before,
                "patch": event.patch,
                "created_at": event.created_at.isoformat(),
                "evidence_ids": [
                    value for value in event.evidence_ids if value in available_evidence
                ],
            }
            for event in events
        ],
        "decisions": [
            {"statement": decision.statement[:1500], "evidence_ids": decision.evidence_ids}
            for decision in decisions
        ],
    }
    # ponytail: bounded recent context, not full-workspace search; add pagination/retrieval when needed.
    for section in ("history", "decisions", "evidence", "tasks"):
        while (
            context[section] and len(json.dumps(context, ensure_ascii=False).encode()) > 64 * 1024
        ):
            context[section].pop()
    retained_tasks = {task["id"] for task in context["tasks"]}
    context["evidence"] = [
        item for item in context["evidence"] if item["task_id"] in retained_tasks
    ]
    valid_pairs = {(item["task_id"], item["evidence_id"]) for item in context["evidence"]}
    return context, retained_tasks, valid_pairs


def _parse_model_answer(raw: str, context: dict) -> ModelAnswer:
    text = (raw or "").strip()
    fenced = re.match(r"^```(?:json)?\s*(\{.*\})\s*```$", text, re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()
    try:
        return ModelAnswer.model_validate_json(text)
    except ValueError:
        pass
    start, end = text.find("{"), text.rfind("}")
    if 0 <= start < end:
        try:
            obj = json.loads(text[start : end + 1])
            if isinstance(obj, dict) and isinstance(obj.get("answer"), str):
                obj.setdefault("citations", [])
                obj.setdefault("unknowns", [])
                return ModelAnswer.model_validate(obj)
        except ValueError:
            pass
    known_tasks = {t["id"] for t in context.get("tasks", []) if t.get("id")}
    ev_to_task = {
        e["evidence_id"]: e["task_id"]
        for e in context.get("evidence", [])
        if e.get("evidence_id") and e.get("task_id")
    }
    citations: list[Citation] = []
    seen: set[tuple[str, str | None]] = set()
    for token in re.findall(
        r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", text
    ):
        if token in ev_to_task:
            pair = (ev_to_task[token], token)
            if pair not in seen:
                seen.add(pair)
                citations.append(Citation(task_id=pair[0], evidence_id=pair[1]))
        elif token in known_tasks:
            pair = (token, None)
            if pair not in seen:
                seen.add(pair)
                citations.append(Citation(task_id=token, evidence_id=None))
    if citations:
        cleaned_prose = re.sub(
            r"\s*[【\[][0-9a-fA-F,\s\-;]+[】\]]",
            "",
            text,
        ).strip()
        if cleaned_prose:
            return ModelAnswer(answer=cleaned_prose, citations=citations, unknowns=[])
    raise ValueError("AI_RESPONSE_INVALID")


def _validate_assistant_url(base_url: str) -> str:
    parsed = urlsplit(base_url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise HTTPException(503, "AI_CONFIGURATION_INVALID")
    return base_url.rstrip("/")


def _invoke_assistant_provider(
    base_url: str,
    api_key: str,
    model: str,
    output_mode: str,
    question: str,
    context: dict,
    deadline: float,
    transport,
) -> ModelAnswer:
    endpoint = _validate_assistant_url(base_url) + "/chat/completions"
    mode = output_mode if output_mode in {"json_schema", "json_object"} else "json_schema"
    payload: dict = {
        "model": model,
        "temperature": 0,
        "max_tokens": 1800,
        "messages": [
            {
                "role": "system",
                "content": PROMPT + "\nJSON schema: " + json.dumps(ModelAnswer.model_json_schema()),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {"untrusted_question": question, "untrusted_workspace_context": context},
                    ensure_ascii=False,
                ),
            },
        ],
        "response_format": {"type": mode},
    }
    if mode == "json_schema":
        payload["response_format"]["json_schema"] = {
            "name": "workspace_answer",
            "strict": True,
            "schema": ModelAnswer.model_json_schema(),
        }
    headers = auth_headers(api_key)
    try:
        with httpx.Client(trust_env=False, follow_redirects=False, transport=transport) as client:
            for attempt in range(2):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise HTTPException(504, "AI_TIMEOUT")
                with client.stream(
                    "POST",
                    endpoint,
                    headers=headers,
                    json=payload,
                    timeout=remaining,
                ) as response:
                    if (
                        response.status_code in {400, 422}
                        and attempt == 0
                        and mode == "json_schema"
                    ):
                        payload["response_format"] = {"type": "json_object"}
                        continue
                    response.raise_for_status()
                    output = bytearray()
                    for chunk in response.iter_bytes():
                        output.extend(chunk)
                        if len(output) > 64 * 1024 or time.monotonic() > deadline:
                            raise HTTPException(504, "AI_OUTPUT_LIMIT")
                try:
                    content = json.loads(output)["choices"][0]["message"]["content"]
                    return _parse_model_answer(content, context)
                except (ValueError, KeyError, TypeError, IndexError):
                    if attempt == 1:
                        raise HTTPException(503, "AI_RESPONSE_INVALID") from None
                    payload["messages"].append(
                        {
                            "role": "user",
                            "content": "Previous output failed JSON validation. Return ONLY a raw JSON object with exact keys: answer, citations, unknowns.",
                        }
                    )
    except httpx.TimeoutException:
        raise HTTPException(504, "AI_TIMEOUT") from None
    except httpx.HTTPError:
        raise HTTPException(503, "AI_RESPONSE_INVALID") from None
    raise HTTPException(503, "AI_RESPONSE_INVALID")


def model_answer(question, context, *, transport=None):
    if not settings.llm_configured:
        raise HTTPException(503, "AI_UNAVAILABLE")
    deadline = time.monotonic() + min(75, settings.llm_timeout_seconds)
    try:
        return _invoke_assistant_provider(
            settings.llm_base_url,
            settings.llm_api_key.get_secret_value(),
            settings.llm_model,
            settings.llm_output_mode,
            question,
            context,
            deadline,
            transport,
        )
    except HTTPException as exc:
        if (
            exc.status_code in {503, 504}
            and exc.detail in {"AI_TIMEOUT", "AI_RESPONSE_INVALID"}
            and settings.llm_fallback_configured
            and (deadline - time.monotonic()) > 1.0
        ):
            return _invoke_assistant_provider(
                settings.llm_fallback_base_url,
                settings.llm_fallback_api_key.get_secret_value(),
                settings.llm_fallback_model,
                settings.llm_fallback_output_mode,
                question,
                context,
                deadline,
                transport,
            )
        raise


_EMPTY_ANSWER_MARKERS = (
    "khong co",
    "chua co",
    "hien chua",
    "chua ghi nhan",
    "khong tim thay",
    "0 cong viec",
    "none",
    "no blocked",
    "no overdue",
    "no tasks",
    "nothing",
)


def _verified_empty_set_answer(
    question: str, retrieved: dict, answer: ModelAnswer, dropped: int
) -> bool:
    """Allow an honest empty-set reply with citations=[] only when the queried subset is verified empty."""
    if dropped or answer.citations:
        return False
    ans_fold = fold_vi(answer.answer)
    if not any(marker in ans_fold for marker in _EMPTY_ANSWER_MARKERS):
        return False
    tasks = retrieved.get("tasks", [])
    if not tasks:
        return True
    q_fold = fold_vi(question)
    local_date = retrieved.get("local_date", "")
    if any(tok in q_fold for tok in ("bi chan", "dang vuong", "cho nguoi khac", "blocked", "vuong")):
        return not any(t.get("status") == "blocked" for t in tasks)
    if any(tok in q_fold for tok in ("qua han", "tre han", "overdue")):
        return not any(
            t.get("status") not in {"done", "cancelled"}
            and t.get("due_date")
            and t["due_date"] < local_date
            for t in tasks
        )
    if any(tok in q_fold for tok in ("da xong", "hoan thanh", "done", "completed")):
        return not any(t.get("status") == "done" for t in tasks)
    if any(tok in q_fold for tok in ("doi han", "doi deadline", "thay doi han", "deadline")):
        return not any(
            ev.get("operation") in {"PATCH", "MANUAL_PATCH"}
            and isinstance(ev.get("patch"), dict)
            and "due_date" in ev["patch"]
            for ev in retrieved.get("history", [])
        )
    if any(tok in q_fold for tok in ("quyet dinh", "da chot", "decision")):
        return len(retrieved.get("decisions", [])) == 0
    return False


def ask_workspace(db, context, body, *, transport=None):
    if not body.consent_to_process:
        raise HTTPException(403, "CONSENT_REQUIRED")
    if not settings.llm_configured:
        raise HTTPException(503, "AI_UNAVAILABLE")
    retrieved, task_ids, evidence_pairs = retrieve_context(
        db, context["workspace"], body.project_id, question=body.question
    )
    answer = model_answer(body.question, retrieved, transport=transport)
    supported = [
        citation
        for citation in answer.citations
        if citation.task_id in task_ids
        and (
            citation.evidence_id is None
            or (citation.task_id, citation.evidence_id) in evidence_pairs
        )
    ]
    dropped = len(answer.citations) - len(supported)
    unknowns = [value[:500] for value in answer.unknowns]
    if dropped:
        unknowns = unknowns[:18] + ["Đã bỏ trích dẫn không khớp dữ liệu trong không gian hiện tại."]
    if not supported:
        if _verified_empty_set_answer(body.question, retrieved, answer, dropped):
            total_scope = retrieved.get("total_tasks_in_scope", 0)
            shown = len(retrieved.get("tasks", []))
            if total_scope > shown and not unknowns:
                unknowns = [
                    f"Ngữ cảnh giới hạn trong {shown}/{total_scope} công việc phù hợp nhất của phạm vi đã chọn."
                ]
            return AssistantAnswer(answer=answer.answer, citations=[], unknowns=unknowns)
        # Unsupported prose cannot be returned as a grounded workspace fact.
        return AssistantAnswer(
            answer="Chưa có đủ trích dẫn hợp lệ để trả lời từ dữ liệu hiện có. Hãy mở công việc hoặc cung cấp thêm nguồn đã được phép.",
            citations=[],
            unknowns=unknowns[:18]
            + ["Không có trích dẫn công việc hợp lệ trong câu trả lời của mô hình."],
        )
    text = answer.answer
    question = "".join(
        char
        for char in unicodedata.normalize("NFD", body.question.casefold())
        if not unicodedata.combining(char)
    ).replace("đ", "d")
    if any(
        term in question
        for term in (
            "ban nhap",
            "soan",
            "draft",
            "viet bao cao",
            "tao bao cao",
            "tong hop bao cao",
            "write a report",
            "generate report",
        )
    ):
        text = (
            "BẢN NHÁP — Chưa gửi báo cáo, chưa hoàn thành công việc và không thay đổi dữ liệu.\n\n"
            + text
        )
    return AssistantAnswer(answer=text, citations=supported, unknowns=unknowns)


@router.post("/v1/assistant/ask", response_model=AssistantAnswer)
def ask(body: AskInput, context=Depends(current), db=Depends(get_db)):
    if not body.consent_to_process:
        raise HTTPException(403, "CONSENT_REQUIRED")
    stamp = time.monotonic()
    with _ask_lock:
        for key in list(_ask_times):
            while _ask_times[key] and stamp - _ask_times[key][0] >= 60:
                _ask_times[key].popleft()
            if not _ask_times[key]:
                del _ask_times[key]
        history = _ask_times[context["workspace"].id]
        if len(history) >= 6:
            raise HTTPException(429, "ASSISTANT_RATE_LIMIT")
        history.append(stamp)
    return ask_workspace(db, context, body)
