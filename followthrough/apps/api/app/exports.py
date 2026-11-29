"""Authenticated project handover from canonical state; no AI or destination writes."""

import html
import re

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy import select

from app.auth import current
from app.db import Evidence, Project, Proposal, SourceEvent, Task, TaskEvent, TaskEvidence, get_db
from app.serialize import evidence_json, task_json
from app.workflow import scoped

router = APIRouter()


def _evidence(db, task):
    rows = db.scalars(
        select(Evidence)
        .join(TaskEvidence, TaskEvidence.evidence_id == Evidence.id)
        .join(SourceEvent, SourceEvent.id == Evidence.source_event_id)
        .where(
            TaskEvidence.task_id == task.id,
            Evidence.workspace_id == task.workspace_id,
            SourceEvent.workspace_id == task.workspace_id,
            SourceEvent.project_id == task.project_id,
        )
        .order_by(Evidence.id)
        .limit(3)
    ).all()
    output = []
    for evidence in rows:
        source = db.get(SourceEvent, evidence.source_event_id)
        removed = evidence.unavailable or bool(source.data.get("removed"))
        item = evidence_json(db, evidence)
        # Removed content can survive in legacy evidence rows: never export it.
        if removed:
            item.update(quote="", unavailable=True, source_url=None)
        output.append(item)
    return output


@router.get("/v1/projects/{project_id}/handover")
def handover(project_id: str, context=Depends(current), db=Depends(get_db)):
    workspace_id = context["workspace"].id
    project = scoped(db, Project, project_id, workspace_id)
    rows = db.scalars(
        select(Task)
        .where(Task.workspace_id == workspace_id, Task.project_id == project.id)
        .order_by(Task.created_at, Task.id)
        .limit(101)
    ).all()
    groups = {"open": [], "blocked": [], "done": [], "cancelled": []}
    for task in rows[:100]:
        first = db.scalar(
            select(TaskEvent)
            .where(
                TaskEvent.workspace_id == workspace_id,
                TaskEvent.task_id == task.id,
                TaskEvent.operation == "CREATE",
            )
            .order_by(TaskEvent.created_at, TaskEvent.id)
            .limit(1)
        )
        item = task_json(db, task)
        item.update(
            evidence=_evidence(db, task),
            creator_actor=first.actor if first else None,
            creator_actor_label="Recorded mutation actor; not inferred requester or assignee",
            requester_id=None,
            unknowns=[
                field
                for field, value in (
                    ("owner", task.owner_id),
                    ("due_date", task.due_date),
                    ("requester", None),
                )
                if value is None
            ],
        )
        group = task.status if task.status in {"blocked", "done", "cancelled"} else "open"
        groups[group].append(item)
    pending = db.scalars(
        select(Proposal)
        .where(
            Proposal.workspace_id == workspace_id,
            Proposal.project_id == project.id,
            Proposal.status == "pending",
        )
        .order_by(Proposal.created_at, Proposal.id)
        .limit(101)
    ).all()
    return {
        "project": {"id": project.id, "name": project.name},
        "groups": groups,
        "pending_proposals": [
            {
                "id": p.id,
                "operation": p.operation,
                "target_id": p.target_id,
                "title": p.title,
                "uncertainties": p.uncertainties,
                "committed": False,
            }
            for p in pending[:100]
        ],
        "limits": {
            "tasks": 100,
            "evidence_per_task": 3,
            "pending_proposals": 100,
            "tasks_truncated": len(rows) > 100,
            "proposals_truncated": len(pending) > 100,
        },
        "destination_contract": {
            "trello": "implemented",
            "jira": "not_configured",
            "calendar": "ics_export",
        },
        "notice": "Canonical tasks only. Pending proposals are separate and not committed. Destination capabilities do not imply a live connection.",
    }


def _plain(value):
    # Plain-text response plus escaping prevents HTML/link/heading injection on later preview.
    text = str(value if value is not None else "Chưa rõ")
    text = " ".join(text.splitlines())
    return re.sub(r"([\\`*_{}\[\]()#+.!|>~-])", r"\\\1", html.escape(text, quote=False))


@router.get("/v1/projects/{project_id}/handover.md", response_class=PlainTextResponse)
def handover_markdown(project_id: str, context=Depends(current), db=Depends(get_db)):
    data = handover(project_id, context, db)
    lines = [
        f"# Bàn giao: {_plain(data['project']['name'])}",
        "",
        "Công việc đã xác nhận; đề xuất chưa duyệt nằm riêng bên dưới.",
        "",
    ]
    for group, label in (
        ("open", "Đang mở"),
        ("blocked", "Bị chặn"),
        ("done", "Hoàn tất"),
        ("cancelled", "Đã hủy"),
    ):
        lines.extend([f"## {label}", ""])
        for task in data["groups"][group]:
            lines.extend(
                [
                    f"### {_plain(task['title'])}",
                    f"ID: {_plain(task['id'])}; owner: {_plain(task['owner_name'])}; hạn: {_plain(task['due_date'])}",
                    f"Trạng thái: {_plain(task['status'])}; version: {task['version']}; sync: {_plain(task['sync_state'])}",
                    f"Actor tạo bản ghi: {_plain(task['creator_actor'])}; requester: Chưa rõ",
                    _plain(task["description"]),
                    "Chưa rõ: " + _plain(", ".join(task["unknowns"])),
                ]
            )
            for evidence in task["evidence"]:
                quote = "Nguồn không còn khả dụng" if evidence["unavailable"] else evidence["quote"]
                lines.append(
                    f"- Nguồn {_plain(evidence['source_event_id'])}, offsets {evidence['char_start']}:{evidence['char_end']}: {_plain(quote)}"
                )
            lines.append("")
    lines.extend(["## Đề xuất đang chờ — chưa thực thi", ""])
    for proposal in data["pending_proposals"]:
        lines.append(
            f"- {_plain(proposal['id'])}: {_plain(proposal['operation'])} — {_plain(proposal['title'])}"
        )
    lines.extend(
        [
            "",
            "Trello: adapter đã triển khai; Jira: chưa cấu hình; Calendar: ICS export.",
            "Không xác nhận kết nối live hoặc thao tác bên ngoài.",
            "Giới hạn: 100 công việc, 100 đề xuất, 3 bằng chứng/công việc.",
        ]
    )
    if data["limits"]["tasks_truncated"] or data["limits"]["proposals_truncated"]:
        lines.append("Kết quả bị giới hạn; bản này không chứa toàn bộ dự án.")
    return PlainTextResponse("\n".join(lines), headers={"Cache-Control": "no-store"})
