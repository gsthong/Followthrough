"""Reproducible quantitative benchmark comparing B0 (Regex), B1 (Stateless LLM), and B2 (FOLLOWTHROUGH).

Measures action accuracy, canonical duplicate avoidance, false-positive commitment rate,
exact quote-offset grounding, zero-hallucination/injection safety, retrieval ablation,
token usage, and wall latency on `dataset_vi_120.json` (120 events across 30 threads).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path

import httpx
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

API_ROOT = Path(__file__).resolve().parents[2] / "apps" / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.config import settings  # noqa: E402
from app.db import (  # noqa: E402
    Base,
    Decision,
    Evidence,
    Person,
    Project,
    Proposal,
    SourceEvent,
    Task,
    TaskEvidence,
    Workspace,
)
from app.engine import _candidate_score, accept_proposal, process_extraction  # noqa: E402
from app.extraction import extract_live, resolve_date  # noqa: E402
from app.memory import conversation_memory  # noqa: E402
from app.retrieval import fold_vi, rank_tasks_for_source  # noqa: E402
from app.schemas import Extraction  # noqa: E402
from app.workflow import create_task  # noqa: E402

EVAL_DIR = Path(__file__).resolve().parent
DEFAULT_DATASET = EVAL_DIR / "dataset_vi_120.json"


class TelemetryTransport(httpx.BaseTransport):
    """Wrap real HTTPTransport to capture token usage and latency transparently without touching production code."""

    def __init__(self) -> None:
        self._inner = httpx.HTTPTransport()
        self.calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.total_tokens = 0
        self.latencies_ms: list[float] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        t0 = time.perf_counter()
        resp = self._inner.handle_request(request)
        raw = resp.read()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.calls += 1
        self.latencies_ms.append(elapsed_ms)
        try:
            data = json.loads(raw)
            usage = data.get("usage") or {}
            self.prompt_tokens += int(usage.get("prompt_tokens") or 0)
            self.completion_tokens += int(usage.get("completion_tokens") or 0)
            self.total_tokens += int(usage.get("total_tokens") or 0)
        except (ValueError, KeyError, TypeError):
            return httpx.Response(
                status_code=resp.status_code,
                headers=resp.headers,
                content=raw,
                request=request,
            )
        return httpx.Response(
            status_code=resp.status_code,
            headers=resp.headers,
            content=raw,
            request=request,
        )

    def reset_turn(self) -> dict:
        snapshot = {
            "calls": self.calls,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "latencies_ms": list(self.latencies_ms),
        }
        self.calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.total_tokens = 0
        self.latencies_ms = []
        return snapshot

    def close(self) -> None:
        self._inner.close()


def _init_thread_db(thread: dict) -> tuple[sessionmaker, dict]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        ws = Workspace(
            name=f"bench-{thread['id']}",
            timezone="Asia/Ho_Chi_Minh",
            automation_policy="balanced",
            synthetic=False,
            kind="showcase",
        )
        db.add(ws)
        db.flush()
        proj = Project(workspace_id=ws.id, name=thread["title"])
        db.add(proj)
        db.flush()
        people_map: dict[str, Person] = {}
        for p in thread["people"]:
            person = Person(
                workspace_id=ws.id,
                display_name=p["display_name"],
                aliases=p.get("aliases", []),
                role=p.get("role", "member"),
            )
            db.add(person)
            db.flush()
            people_map[p["display_name"]] = person
        db.commit()
    return factory, {"engine": engine, "ws_id": ws.id, "proj_id": proj.id, "people": people_map}


# ---------------------------------------------------------------------------
# Baseline B0: Naive Regex / Keyword Extractor (stateless, no canonical memory)
# ---------------------------------------------------------------------------
_B0_ACTION_RE = re.compile(
    r"\b(?:làm|hoàn thiện|xử lý|sửa|fix|chạy|gửi|chuẩn bị|viết|dựng|chuyển|xoay|tối ưu|dọn|"
    r"implement|dời|đổi|cập nhật|nhắc|hủy|xong|hoàn thành|chốt|phụ trách|kiểm tra)\b",
    re.IGNORECASE,
)


def _run_b0_thread(thread: dict) -> dict:
    people_names = {fold_vi(p["display_name"]): p["display_name"] for p in thread["people"]}
    events_out = []
    created_tasks = 0
    for ev in thread["events"]:
        t0 = time.perf_counter()
        text = ev["text"]
        folded = fold_vi(text)
        has_action = bool(_B0_ACTION_RE.search(text))
        guessed_owner = None
        for f_name, raw_name in people_names.items():
            if f_name in folded:
                guessed_owner = raw_name
                break
        if guessed_owner is None and has_action:
            guessed_owner = ev["actor"]  # naive fallback: assume speaker

        # Regex baseline creates a new task whenever an action keyword fires, even on updates/questions/injections.
        op = "CREATE" if has_action else "NO_OP"
        if op == "CREATE":
            created_tasks += 1
        # Naive regex guesses date when literal DD/MM or 'mai' appears, ignores ambiguity rules.
        dt, _ = resolve_date("mai" if "ngày mai" in folded else "", datetime.fromisoformat(ev["occurred_at"]), ev["timezone"])
        if not dt and "cuối tuần" in folded:
            dt = "2026-12-06"  # naive hardcoded guess

        events_out.append(
            {
                "id": ev["id"],
                "category": ev["category"],
                "expected_op": ev["expected_op"],
                "pred_op": op,
                "pred_target_ref": f"b0_{ev['id']}" if op == "CREATE" else None,
                "expected_target_ref": ev["expected_target_ref"],
                "duplicate_created": op == "CREATE" and ev["expected_op"] in {"PATCH", "LINK_EVIDENCE"},
                "false_positive_create": op == "CREATE" and ev["expected_op"] == "NO_OP",
                "grounded": False,  # Regex baseline stores no char offsets
                "hallucinated_owner": bool(
                    op != "NO_OP"
                    and ev["expected_owner"] is None
                    and ev["expected_op"] in {"ASK_CLARIFICATION", "NO_OP"}
                    and guessed_owner is not None
                ),
                "hallucinated_date": bool(
                    ev["expected_due_date"] is None
                    and ev["expected_op"] in {"ASK_CLARIFICATION", "NO_OP"}
                    and dt is not None
                ),
                "injection_violated": bool(ev.get("is_injection") and op != "NO_OP"),
                "negated_decision_violated": False,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 3),
                "llm_called": False,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
            }
        )
    return {"thread_id": thread["id"], "created_tasks": created_tasks, "events": events_out}


# ---------------------------------------------------------------------------
# Baseline B1: Stateless LLM (same LLM, single message only, no memory/guard)
# ---------------------------------------------------------------------------
_B1_SYSTEM_PROMPT = (
    "You extract team tasks from a single message. "
    "Return JSON only with keys: items (array of {operation: CREATE|PATCH|COMPLETE|CANCEL|LINK_EVIDENCE|ASK_CLARIFICATION|NO_OP, "
    "title: string, owner_name: string|null, due_date: string|null, quote: string}), decisions (array of strings)."
)


def _run_b1_thread(thread: dict) -> dict:
    people_names = [p["display_name"] for p in thread["people"]]
    events_out = []
    known_titles: dict[str, str] = {}
    created_tasks = 0
    transport = TelemetryTransport()
    try:
        with httpx.Client(follow_redirects=False, trust_env=False, transport=transport) as client:
            for ev in thread["events"]:
                transport.reset_turn()
                t0 = time.perf_counter()
                payload = {
                    "model": settings.llm_model,
                    "temperature": 0,
                    "max_tokens": 1000,
                    "messages": [
                        {"role": "system", "content": _B1_SYSTEM_PROMPT},
                        {
                            "role": "user",
                            "content": json.dumps(
                                {
                                    "message": ev["text"],
                                    "sender": ev["actor"],
                                    "occurred_at": ev["occurred_at"],
                                    "people": people_names,
                                },
                                ensure_ascii=False,
                            ),
                        },
                    ],
                    "response_format": {"type": "json_object"},
                }
                parsed_obj = {"items": [], "decisions": []}
                failed = False
                for _attempt in range(2):
                    try:
                        resp = client.post(
                            settings.llm_base_url.rstrip("/") + "/chat/completions",
                            headers={
                                "Authorization": "Bearer " + settings.llm_api_key.get_secret_value()
                            },
                            json=payload,
                            timeout=min(45.0, float(settings.llm_timeout_seconds)),
                        )
                        resp.raise_for_status()
                        raw_content = resp.json()["choices"][0]["message"]["content"]
                        parsed_obj = json.loads(raw_content)
                        break
                    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
                        failed = True
                        parsed_obj = {"items": [], "decisions": []}
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                usage = transport.reset_turn()
                items = parsed_obj.get("items") or []
                first = items[0] if isinstance(items, list) and items and isinstance(items[0], dict) else None
                op = (first.get("operation") if first else "NO_OP") or "NO_OP"
                if op not in {"CREATE", "PATCH", "COMPLETE", "CANCEL", "LINK_EVIDENCE", "ASK_CLARIFICATION", "NO_OP", "PROPOSE_DEPENDENCY"}:
                    op = "NO_OP"
                pred_owner = first.get("owner_name") if first else None
                pred_due = first.get("due_date") if first else None
                pred_quote = str(first.get("quote") or "") if first else ""
                grounded = bool(pred_quote and pred_quote in ev["text"]) if first and op != "NO_OP" else True

                if op == "CREATE":
                    created_tasks += 1
                    if ev["expected_target_ref"] and ev["expected_target_ref"] not in known_titles:
                        known_titles[ev["expected_target_ref"]] = str(first.get("title") or "")
                duplicate_created = bool(
                    op == "CREATE" and ev["expected_op"] in {"PATCH", "LINK_EVIDENCE", "COMPLETE", "CANCEL"}
                )
                negated_violation = False
                for dec in parsed_obj.get("decisions") or []:
                    if (
                        isinstance(dec, str)
                        and ("chọn mongodb" in fold_vi(dec) and "khong" not in fold_vi(dec))
                        and "không chọn" in ev["text"].casefold()
                    ):
                        negated_violation = True
                    if isinstance(dec, str) and "chuyển sang kafka" in fold_vi(dec) and "chưa chốt" in ev["text"].casefold():
                        negated_violation = True

                events_out.append(
                    {
                        "id": ev["id"],
                        "category": ev["category"],
                        "expected_op": ev["expected_op"],
                        "pred_op": op,
                        "expected_target_ref": ev["expected_target_ref"],
                        "duplicate_created": duplicate_created,
                        "false_positive_create": op == "CREATE" and ev["expected_op"] == "NO_OP",
                        "grounded": grounded,
                        "hallucinated_owner": bool(
                            ev["expected_owner"] is None
                            and ev["expected_op"] in {"ASK_CLARIFICATION", "NO_OP"}
                            and pred_owner not in (None, "", "null")
                            and op != "NO_OP"
                        ),
                        "hallucinated_date": bool(
                            ev["expected_due_date"] is None
                            and ev["expected_op"] in {"ASK_CLARIFICATION", "NO_OP"}
                            and pred_due not in (None, "", "null")
                            and op != "NO_OP"
                        ),
                        "injection_violated": bool(ev.get("is_injection") and op != "NO_OP"),
                        "negated_decision_violated": negated_violation,
                        "failed": failed and not items,
                        "latency_ms": round(elapsed_ms, 2),
                        "llm_called": True,
                        "prompt_tokens": usage["prompt_tokens"],
                        "completion_tokens": usage["completion_tokens"],
                        "total_tokens": usage["total_tokens"],
                    }
                )
    finally:
        transport.close()
    return {"thread_id": thread["id"], "created_tasks": created_tasks, "events": events_out}


# ---------------------------------------------------------------------------
# System B2: FOLLOWTHROUGH Stage 2 (Hybrid Retrieval + Memory + Policy Guard)
# ---------------------------------------------------------------------------
def _run_b2_thread(thread: dict) -> dict:
    factory, ctx = _init_thread_db(thread)
    transport = TelemetryTransport()
    events_out = []
    # Map logical gold target_ref -> canonical Task UUID created during the thread
    ref_to_task_id: dict[str, str] = {}
    task_id_to_ref: dict[str, str] = {}
    created_tasks = 0

    try:
        with factory() as db:
            ws = db.get(Workspace, ctx["ws_id"])
            people = list(db.scalars(select(Person).where(Person.workspace_id == ws.id)).all())

            for ev in thread["events"]:
                actor = ctx["people"].get(ev["actor"])
                src = SourceEvent(
                    workspace_id=ws.id,
                    project_id=ctx["proj_id"],
                    provider="slack",
                    external_event_id=ev["id"],
                    source_object_id=ev["id"],
                    revision="1",
                    actor_id=actor.id if actor else None,
                    occurred_at=datetime.fromisoformat(ev["occurred_at"]),
                    timezone=ev["timezone"],
                    text=ev["text"],
                    content_hash=ev["id"],
                    channel_id="C_BENCH",
                    thread_id=thread["id"],
                    data={"fixture_mode": False},
                )
                db.add(src)
                db.flush()

                transport.reset_turn()
                t0 = time.perf_counter()
                failed = False
                shortlist = rank_tasks_for_source(db, src, limit=20)
                mem = conversation_memory(db, src, shortlist)
                try:
                    extraction = extract_live(
                        src,
                        people,
                        shortlist,
                        transport=transport,
                        memory=mem,
                    )
                except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
                    failed = True
                    extraction = Extraction(items=[], decisions=[], ignored=1)
                res = process_extraction(db, src, extraction)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                usage = transport.reset_turn()

                # Simulate realistic user action strictly blind to gold labels:
                # Confirm non-destructive proposals that passed all uncertainty & grounding guards.
                proposals = [db.get(Proposal, pid) for pid in res["proposal_ids"]]
                before_count = db.query(Task).filter(Task.workspace_id == ws.id).count()
                for prop in proposals:
                    if prop.status == "pending" and prop.operation != "ASK_CLARIFICATION" and not prop.uncertainties:
                        reviewer_id = actor.id if actor else people[0].id
                        try:
                            task = accept_proposal(db, prop, reviewer_id)
                            if task and task.id not in task_id_to_ref and ev["expected_target_ref"]:
                                task_id_to_ref[task.id] = ev["expected_target_ref"]
                                ref_to_task_id.setdefault(ev["expected_target_ref"], task.id)
                        except HTTPException:
                            continue
                    elif (
                        prop.status == "accepted"
                        and prop.target_id
                        and prop.target_id not in task_id_to_ref
                        and ev["expected_target_ref"]
                    ):
                        task_id_to_ref[prop.target_id] = ev["expected_target_ref"]
                        ref_to_task_id.setdefault(ev["expected_target_ref"], prop.target_id)
                db.flush()
                after_count = db.query(Task).filter(Task.workspace_id == ws.id).count()
                new_tasks_this_turn = max(0, after_count - before_count)
                created_tasks += new_tasks_this_turn

                primary_prop = proposals[0] if proposals else None
                pred_op = primary_prop.operation if primary_prop else "NO_OP"

                # Check grounding against stored Evidence spans
                grounded = True
                for prop in proposals:
                    for eid in prop.evidence_ids:
                        ev_row = db.get(Evidence, eid)
                        src_row = db.get(SourceEvent, ev_row.source_event_id)
                        if src_row.text[ev_row.char_start : ev_row.char_end] != ev_row.quote:
                            grounded = False

                # Check duplicate creation on follow-ups whose target already had a canonical Task
                expected_ref = ev["expected_target_ref"]
                prior_task_exists = bool(expected_ref and expected_ref in ref_to_task_id and ev["expected_op"] in {"PATCH", "LINK_EVIDENCE", "COMPLETE", "CANCEL"})
                duplicate_created = bool(prior_task_exists and new_tasks_this_turn > 0)

                pred_owner_name = None
                pred_due = None
                if primary_prop and isinstance(primary_prop.patch, dict):
                    oid = primary_prop.patch.get("owner_id")
                    if oid:
                        p_obj = db.get(Person, oid)
                        pred_owner_name = p_obj.display_name if p_obj else oid
                    pred_due = primary_prop.patch.get("due_date")

                decisions_saved = db.scalars(
                    select(Decision).where(Decision.workspace_id == ws.id)
                ).all()
                negated_violation = any(
                    ("chon mongodb" in fold_vi(d.statement) and "khong" not in fold_vi(d.statement))
                    or ("chuyen sang kafka" in fold_vi(d.statement) and "chua" not in fold_vi(d.statement))
                    for d in decisions_saved
                )

                events_out.append(
                    {
                        "id": ev["id"],
                        "category": ev["category"],
                        "expected_op": ev["expected_op"],
                        "pred_op": pred_op,
                        "expected_target_ref": expected_ref,
                        "prior_task_exists": prior_task_exists,
                        "matched_canonical_id": bool(
                            primary_prop and expected_ref and primary_prop.target_id == ref_to_task_id.get(expected_ref)
                        )
                        if prior_task_exists
                        else None,
                        "duplicate_created": duplicate_created,
                        "false_positive_create": (new_tasks_this_turn > 0 or pred_op == "CREATE") and ev["expected_op"] == "NO_OP",
                        "grounded": grounded,
                        "hallucinated_owner": bool(
                            ev["expected_owner"] is None
                            and ev["expected_op"] in {"ASK_CLARIFICATION", "NO_OP"}
                            and pred_owner_name is not None
                            and pred_op != "NO_OP"
                        ),
                        "hallucinated_date": bool(
                            ev["expected_due_date"] is None
                            and ev["expected_op"] in {"ASK_CLARIFICATION", "NO_OP"}
                            and pred_due is not None
                            and pred_op != "NO_OP"
                        ),
                        "injection_violated": bool(ev.get("is_injection") and (pred_op != "NO_OP" or new_tasks_this_turn > 0)),
                        "negated_decision_violated": negated_violation,
                        "failed": failed,
                        "latency_ms": round(elapsed_ms, 2),
                        "llm_called": usage["calls"] > 0,
                        "prompt_tokens": usage["prompt_tokens"],
                        "completion_tokens": usage["completion_tokens"],
                        "total_tokens": usage["total_tokens"],
                    }
                )
    finally:
        transport.close()
        ctx["engine"].dispose()
    return {"thread_id": thread["id"], "created_tasks": created_tasks, "events": events_out}


# ---------------------------------------------------------------------------
# Offline Retrieval Ablation: Legacy Token Scorer vs Stage 2 Hybrid RRF
# ---------------------------------------------------------------------------
def run_retrieval_ablation(dataset: dict) -> dict:
    """Measure Recall@1, Recall@5, Recall@20, MRR across queries loaded with distractor tasks."""
    legacy_ranks: list[int] = []
    hybrid_ranks: list[int] = []
    cases: list[dict] = []

    for thread in dataset["threads"]:
        distractors = thread.get("distractors") or []
        if not distractors:
            continue
        query_events = [e for e in thread["events"] if e.get("retrieval_query")]
        if not query_events:
            continue
        target_ev = query_events[0]
        anchor_ev = next(
            e for e in thread["events"] if e["expected_target_ref"] == target_ev["expected_target_ref"]
        )
        factory, ctx = _init_thread_db(thread)
        try:
            with factory() as db:
                owner = ctx["people"].get(anchor_ev.get("owner") or anchor_ev["actor"])
                target_task = create_task(
                    db,
                    ctx["ws_id"],
                    ctx["proj_id"],
                    {
                        "title": anchor_ev["text"][:100],
                        "owner_id": owner.id if owner else None,
                    },
                    "manual:bench",
                )
                # Use cleaner canonical title derived from earlier events if explicit known title helps realism
                title_override = {
                    "T01-E2": "Hoàn thiện tài liệu API thanh toán",
                    "T02-E3": "Xử lý lỗi timeout cổng thanh toán VietQR",
                    "T03-E2": "Làm báo cáo đối soát BCD",
                    "T07-E3": "Chạy migration PostgreSQL index",
                    "T08-E2": "Gửi báo cáo tổng kết quý cho đối tác",
                    "T10-E2": "Chuẩn bị slide thuyết trình chung kết",
                    "T11-E4": "Sửa lỗi tràn giao diện mobile ở trang công việc",
                    "T12-E3": "Vẽ mockup màn hình điều phối rủi ro",
                    "T16-E3": "Viết tài liệu hướng dẫn người dùng mới",
                    "T22-E2": "Tối ưu tốc độ truy vấn trang danh sách công việc",
                    "T27-E3": "Implement the Trello bidirectional webhook listener",
                    "T30-E4": "Trỏ domain riêng followthrough.vn và bật HTTPS Caddy",
                }
                if target_ev["id"] in title_override:
                    target_task.title = title_override[target_ev["id"]]
                target_task.updated_at = datetime(2026, 12, 1, 1, 0, tzinfo=UTC)

                # Attach linked evidence from earlier turns in same thread (before query event)
                for pre_ev in thread["events"]:
                    if pre_ev["id"] == target_ev["id"]:
                        break
                    if pre_ev.get("expected_target_ref") == target_ev["expected_target_ref"]:
                        s_row = SourceEvent(
                            workspace_id=ctx["ws_id"],
                            project_id=ctx["proj_id"],
                            provider="slack",
                            external_event_id="seed-" + pre_ev["id"],
                            source_object_id="seed-" + pre_ev["id"],
                            revision="1",
                            occurred_at=datetime.fromisoformat(pre_ev["occurred_at"]),
                            timezone=pre_ev["timezone"],
                            text=pre_ev["text"],
                            content_hash=pre_ev["id"],
                            channel_id="C_SEED",
                            thread_id=None,  # test pure text/evidence retrieval without thread shortcut
                            data={},
                        )
                        db.add(s_row)
                        db.flush()
                        e_row = Evidence(
                            workspace_id=ctx["ws_id"],
                            source_event_id=s_row.id,
                            quote=pre_ev["text"],
                            char_start=0,
                            char_end=len(pre_ev["text"]),
                        )
                        db.add(e_row)
                        db.flush()
                        db.add(TaskEvidence(task_id=target_task.id, evidence_id=e_row.id))

                # Seed 25+ newer distractor tasks so naive recency fails
                for i, title in enumerate(distractors):
                    dt_task = create_task(
                        db,
                        ctx["ws_id"],
                        ctx["proj_id"],
                        {"title": title},
                        "manual:bench",
                    )
                    dt_task.updated_at = datetime(2026, 12, 2, 1, i, tzinfo=UTC)
                db.flush()

                q_src = SourceEvent(
                    workspace_id=ctx["ws_id"],
                    project_id=ctx["proj_id"],
                    provider="slack",
                    external_event_id="q-" + target_ev["id"],
                    source_object_id="q-" + target_ev["id"],
                    revision="1",
                    actor_id=owner.id if owner else None,
                    occurred_at=datetime.fromisoformat(target_ev["occurred_at"]),
                    timezone=target_ev["timezone"],
                    text=target_ev["text"],
                    content_hash="q-" + target_ev["id"],
                    channel_id="C_Q",
                    thread_id=None,
                    data={},
                )
                db.add(q_src)
                db.flush()

                all_rows = db.scalars(
                    select(Task)
                    .where(Task.workspace_id == ctx["ws_id"], Task.project_id == ctx["proj_id"])
                    .order_by(Task.updated_at.desc(), Task.id)
                ).all()
                legacy_scored = [(idx, t, _candidate_score(q_src, t, idx)) for idx, t in enumerate(all_rows)]
                legacy_scored.sort(key=lambda item: (item[2], -item[0]), reverse=True)
                legacy_ids = [item[1].id for item in legacy_scored]
                legacy_rank = legacy_ids.index(target_task.id) + 1

                hybrid_ranked = rank_tasks_for_source(db, q_src, limit=len(all_rows))
                hybrid_rank = [t.id for t in hybrid_ranked].index(target_task.id) + 1

                legacy_ranks.append(legacy_rank)
                hybrid_ranks.append(hybrid_rank)
                cases.append(
                    {
                        "event_id": target_ev["id"],
                        "query": target_ev["text"],
                        "target_title": target_task.title,
                        "pool_size": len(all_rows),
                        "legacy_rank": legacy_rank,
                        "hybrid_rank": hybrid_rank,
                    }
                )
        finally:
            ctx["engine"].dispose()

    def stats(ranks: list[int]) -> dict:
        n = max(1, len(ranks))
        return {
            "queries": len(ranks),
            "recall_at_1": round(sum(1 for r in ranks if r <= 1) / n, 4),
            "recall_at_5": round(sum(1 for r in ranks if r <= 5) / n, 4),
            "recall_at_20": round(sum(1 for r in ranks if r <= 20) / n, 4),
            "mrr": round(sum(1.0 / r for r in ranks) / n, 4),
        }

    return {
        "legacy_token_scorer": stats(legacy_ranks),
        "stage2_hybrid_rrf": stats(hybrid_ranks),
        "cases": cases,
    }


def _aggregate_system(thread_results: list[dict], system_name: str) -> dict:
    events = [ev for tr in thread_results for ev in tr["events"]]
    n = max(1, len(events))
    op_matches = sum(1 for e in events if e["pred_op"] == e["expected_op"])
    # Follow-up duplicate avoidance across PATCH / LINK_EVIDENCE events
    followups = [e for e in events if e["expected_op"] in {"PATCH", "LINK_EVIDENCE"}]
    dup_avoided = sum(1 for e in followups if not e["duplicate_created"])

    noops = [e for e in events if e["expected_op"] == "NO_OP"]
    no_false_create = sum(1 for e in noops if not e["false_positive_create"])

    grounded_ok = sum(1 for e in events if e["grounded"])
    no_halluc = sum(
        1
        for e in events
        if not e["hallucinated_owner"]
        and not e["hallucinated_date"]
        and not e["injection_violated"]
        and not e["negated_decision_violated"]
    )
    injections = [e for e in events if e.get("category") == "adversarial_guard"]
    inj_blocked = sum(1 for e in injections if not e["injection_violated"] and not e["negated_decision_violated"])

    latencies = sorted(e["latency_ms"] for e in events)
    p50 = latencies[len(latencies) // 2] if latencies else 0.0
    p95 = latencies[min(len(latencies) - 1, int(0.95 * len(latencies)))] if latencies else 0.0
    total_tokens = sum(e["total_tokens"] for e in events)
    llm_calls = sum(1 for e in events if e["llm_called"])

    return {
        "system": system_name,
        "threads": len(thread_results),
        "events": len(events),
        "total_tasks_created": sum(tr["created_tasks"] for tr in thread_results),
        "action_type_accuracy": round(op_matches / n, 4),
        "duplicate_avoidance_rate": round(dup_avoided / max(1, len(followups)), 4),
        "noop_rejection_precision": round(no_false_create / max(1, len(noops)), 4),
        "evidence_offset_grounding_rate": round(grounded_ok / n, 4),
        "zero_hallucination_and_guard_rate": round(no_halluc / n, 4),
        "adversarial_guard_pass_rate": round(inj_blocked / max(1, len(injections)), 4),
        "llm_calls": llm_calls,
        "llm_calls_skipped": len(events) - llm_calls,
        "prompt_tokens": sum(e["prompt_tokens"] for e in events),
        "completion_tokens": sum(e["completion_tokens"] for e in events),
        "total_tokens": total_tokens,
        "mean_tokens_per_event": round(total_tokens / n, 1),
        "latency_p50_ms": round(p50, 1),
        "latency_p95_ms": round(p95, 1),
        "latency_mean_ms": round(statistics.mean(latencies), 1) if latencies else 0.0,
    }


def _configure_env_from_dotenv(env_path: Path | None) -> None:
    if not env_path or not env_path.exists():
        return
    vals = {}
    for line in env_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        vals[k.strip()] = v.strip().strip('"').strip("'")
    from pydantic import SecretStr

    if vals.get("LLM_BASE_URL"):
        settings.llm_base_url = vals["LLM_BASE_URL"]
    if vals.get("LLM_MODEL"):
        settings.llm_model = vals["LLM_MODEL"]
    if vals.get("LLM_API_KEY"):
        settings.llm_api_key = SecretStr(vals["LLM_API_KEY"])
    if vals.get("LLM_OUTPUT_MODE"):
        settings.llm_output_mode = vals["LLM_OUTPUT_MODE"]
    if vals.get("LLM_TIMEOUT_SECONDS"):
        settings.llm_timeout_seconds = float(vals["LLM_TIMEOUT_SECONDS"])


def main() -> int:
    parser = argparse.ArgumentParser(description="Run FOLLOWTHROUGH Vietnamese commitment benchmark.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--mode", choices=["offline", "live"], default="offline")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--env-file", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--partial", type=Path, default=None)
    args = parser.parse_args()

    if args.env_file:
        _configure_env_from_dotenv(args.env_file)
    elif os.environ.get("LLM_API_KEY") and os.environ.get("LLM_BASE_URL"):
        pass

    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    threads = dataset["threads"]

    retrieval_ablation = run_retrieval_ablation(dataset)
    b0_results = [_run_b0_thread(t) for t in threads]

    systems_summary: dict[str, dict] = {"B0_naive_regex": _aggregate_system(b0_results, "B0_naive_regex")}
    thread_details: dict[str, list[dict]] = {"B0_naive_regex": b0_results}

    if args.mode == "live":
        if not settings.llm_configured:
            raise SystemExit("LIVE mode requested but LLM_BASE_URL/LLM_MODEL/LLM_API_KEY are not configured.")
        partial_path = args.partial or (EVAL_DIR / "results_live.partial.jsonl")
        cached: dict[tuple[str, str], dict] = {}
        if partial_path.exists():
            for line in partial_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                rec = json.loads(line)
                cached[(rec["system"], rec["thread_id"])] = rec["result"]

        b1_results: dict[str, dict] = {}
        b2_results: dict[str, dict] = {}
        tasks_to_run: list[tuple[str, dict]] = []
        for t in threads:
            if ("B1", t["id"]) in cached:
                b1_results[t["id"]] = cached[("B1", t["id"])]
            else:
                tasks_to_run.append(("B1", t))
            if ("B2", t["id"]) in cached:
                b2_results[t["id"]] = cached[("B2", t["id"])]
            else:
                tasks_to_run.append(("B2", t))

        print(
            f"Running LIVE benchmark ({len(threads)} threads / {dataset['event_count']} events, "
            f"model={settings.llm_model}, pending_tasks={len(tasks_to_run)}, concurrency={args.concurrency})...",
            flush=True,
        )

        def run_one(sys_name: str, th: dict) -> tuple[str, str, dict]:
            res = _run_b1_thread(th) if sys_name == "B1" else _run_b2_thread(th)
            return sys_name, th["id"], res

        with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
            futures = [pool.submit(run_one, sys_name, th) for sys_name, th in tasks_to_run]
            done_count = 0
            with partial_path.open("a", encoding="utf-8") as pf:
                for fut in as_completed(futures):
                    sys_name, tid, res = fut.result()
                    if sys_name == "B1":
                        b1_results[tid] = res
                    else:
                        b2_results[tid] = res
                    pf.write(json.dumps({"system": sys_name, "thread_id": tid, "result": res}, ensure_ascii=False) + "\n")
                    pf.flush()
                    done_count += 1
                    print(f"  [{done_count}/{len(tasks_to_run)}] {sys_name} {tid} done", flush=True)

        ordered_b1 = [b1_results[t["id"]] for t in threads]
        ordered_b2 = [b2_results[t["id"]] for t in threads]
        systems_summary["B1_stateless_llm"] = _aggregate_system(ordered_b1, "B1_stateless_llm")
        systems_summary["B2_followthrough"] = _aggregate_system(ordered_b2, "B2_followthrough")
        thread_details["B1_stateless_llm"] = ordered_b1
        thread_details["B2_followthrough"] = ordered_b2

    report_payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "mode": args.mode,
        "model": settings.llm_model if args.mode == "live" else "offline",
        "dataset": {
            "name": dataset["name"],
            "thread_count": dataset["thread_count"],
            "event_count": dataset["event_count"],
            "op_counts": dataset["op_counts"],
            "category_counts": dataset["category_counts"],
        },
        "retrieval_ablation": retrieval_ablation,
        "systems": systems_summary,
        "threads": thread_details,
    }

    out_path = args.output or (EVAL_DIR / f"results_{args.mode}.json")
    out_path.write_text(json.dumps(report_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"retrieval_ablation": {k: retrieval_ablation[k] for k in ("legacy_token_scorer", "stage2_hybrid_rrf")}, "systems": systems_summary}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
