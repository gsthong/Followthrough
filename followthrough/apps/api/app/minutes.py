"""Evidence-backed meeting minutes and clean portable output from canonical state.
No new LLM call; do not turn pending proposals into confirmed assignments.
"""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy import select

from app.auth import current
from app.db import Decision, Evidence, Person, Proposal, SourceEvent, Task, TaskEvidence, get_db
from app.workflow import scoped

router = APIRouter()


def build_minutes(db, context, source_id):
    source = scoped(db, SourceEvent, source_id, context["workspace"].id)
    if source.data.get("removed"):
        raise HTTPException(410, "SOURCE_REMOVED")
    evidence = db.scalars(
        select(Evidence).where(
            Evidence.workspace_id == source.workspace_id,
            Evidence.source_event_id == source.id,
            Evidence.unavailable.is_(False),
        )
    ).all()
    evidence_ids = {item.id for item in evidence}
    task_ids = (
        db.scalars(
            select(TaskEvidence.task_id).where(TaskEvidence.evidence_id.in_(evidence_ids))
        ).all()
        if evidence_ids
        else []
    )
    tasks = (
        db.scalars(
            select(Task).where(
                Task.workspace_id == source.workspace_id,
                Task.project_id == source.project_id,
                Task.id.in_(task_ids),
            )
        ).all()
        if task_ids
        else []
    )
    proposals = [
        p
        for p in db.scalars(
            select(Proposal).where(
                Proposal.workspace_id == source.workspace_id,
                Proposal.project_id == source.project_id,
            )
        )
        if evidence_ids.intersection(p.evidence_ids)
    ]
    decisions = [
        d
        for d in db.scalars(
            select(Decision).where(
                Decision.workspace_id == source.workspace_id,
                Decision.project_id == source.project_id,
            )
        )
        if evidence_ids.intersection(d.evidence_ids)
    ]
    person_rows = list(db.scalars(select(Person).where(Person.workspace_id == source.workspace_id)))
    people = {p.id: p.display_name for p in person_rows}
    from app.meeting_identity import attribution

    attribution_by_evidence = {
        e.id: attribution(source.text, e.quote, {p.id: p for p in person_rows}, source.actor_id)
        for e in evidence
    }
    task_evidence = {}
    for task_id, evidence_id in db.execute(
        select(TaskEvidence.task_id, TaskEvidence.evidence_id).where(
            TaskEvidence.task_id.in_([t.id for t in tasks]),
            TaskEvidence.evidence_id.in_(evidence_ids),
        )
    ).all():
        task_evidence.setdefault(task_id, []).append(evidence_id)
    canonical = [
        {
            "id": t.id,
            "title": t.title,
            "owner_id": t.owner_id,
            "owner_name": people.get(t.owner_id),
            "requester_ids": sorted(
                {
                    attribution_by_evidence[eid]["requester_id"]
                    for eid in task_evidence.get(t.id, [])
                    if attribution_by_evidence[eid]["requester_id"]
                }
            ),
            "due_date": t.due_date,
            "status": t.status,
            "version": t.version,
        }
        for t in tasks
    ]
    return {
        "source_event_id": source.id,
        "project_id": source.project_id,
        "occurred_at": source.occurred_at,
        "source_actor": {"id": source.actor_id, "name": people.get(source.actor_id)},
        "tasks": canonical,
        "decisions": [
            {"id": d.id, "statement": d.statement, "evidence_ids": d.evidence_ids}
            for d in decisions
        ],
        "pending": [
            {
                "id": p.id,
                "operation": p.operation,
                "title": p.title,
                "patch": p.patch,
                "uncertainties": p.uncertainties,
            }
            for p in proposals
            if p.status == "pending"
        ],
        "evidence": [
            {
                "id": e.id,
                "quote": e.quote,
                "char_start": e.char_start,
                "char_end": e.char_end,
                "attribution": attribution_by_evidence[e.id],
            }
            for e in evidence
        ],
        "notice": "Người gửi nguồn không mặc định là người giao việc. Owner lấy từ task đã xác nhận; đề xuất chưa duyệt giữ riêng. Không suy diễn speaker khi transcript không có định danh.",
    }


def markdown_minutes(value):
    lines = [
        "# Biên bản công việc FOLLOWTHROUGH",
        f"Nguồn: {value['source_event_id']}",
        f"Thời điểm nguồn: {value['occurred_at'].isoformat()}",
        "",
        "## Công việc đã xác nhận",
    ]
    for task in value["tasks"]:
        lines.extend(
            [
                f"- {task['title']}",
                f"  - Phụ trách: {task['owner_name'] or 'Chưa xác định'}",
                f"  - Hạn: {task['due_date'] or 'Chưa xác định'} | Trạng thái: {task['status']}",
                f"  - Canonical ID: {task['id']} | Phiên bản: {task['version']}",
            ]
        )
    if not value["tasks"]:
        lines.append("- Chưa có công việc đã xác nhận từ nguồn này.")
    lines += ["", "## Quyết định có nguồn"] + [f"- {d['statement']}" for d in value["decisions"]]
    lines += ["", "## Cần người chính kiểm tra"] + [
        f"- [{p['operation']}] {p['title']}: {'; '.join(p['uncertainties']) or 'Chờ duyệt'}"
        for p in value["pending"]
    ]
    lines += ["", "## Trích dẫn gốc"] + [
        f"> {e['quote']}\n> [{e['char_start']}..{e['char_end']}] — {e['id']}"
        for e in value["evidence"]
    ]
    lines += [
        "",
        value["notice"],
        "",
        "Bản xuất không tự gửi lên Trello/Jira/Calendar và không tự hoàn thành công việc.",
    ]
    return "\n".join(lines) + "\n"


@router.get("/v1/sources/{source_id}/minutes")
def minutes(source_id: str, context=Depends(current), db=Depends(get_db)):
    return build_minutes(db, context, source_id)


@router.get("/v1/sources/{source_id}/minutes.md", response_class=PlainTextResponse)
def export_minutes(source_id: str, context=Depends(current), db=Depends(get_db)):
    return PlainTextResponse(
        markdown_minutes(build_minutes(db, context, source_id)),
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="followthrough-minutes.md"',
            "Cache-Control": "no-store",
        },
    )
