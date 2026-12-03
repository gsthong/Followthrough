"""Read-only project coordination from canonical state, never a productivity score.

Drift means >=2 recorded actual due-date changes on an open task. Counts are not
hours, capacity, availability or measured productivity. All follow-ups are drafts.
"""

import json
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.auth import current
from app.db import (
    Dependency,
    Evidence,
    Person,
    Project,
    Proposal,
    SourceEvent,
    Task,
    TaskEvent,
    TaskEvidence,
    get_db,
)
from app.workflow import scoped

router = APIRouter()


def coordination(db, context, project_id, *, today=None):
    workspace = context["workspace"]
    scoped(db, Project, project_id, workspace.id)
    today = today or datetime.now(ZoneInfo(workspace.timezone)).date()
    rows = list(
        db.scalars(
            select(Task)
            .where(Task.workspace_id == workspace.id, Task.project_id == project_id)
            .order_by(Task.updated_at.desc(), Task.id)
            .limit(100)
        )
    )
    ids = {task.id for task in rows}
    people = {
        person.id: person.display_name
        for person in db.scalars(select(Person).where(Person.workspace_id == workspace.id))
    }
    events = (
        list(
            db.scalars(
                select(TaskEvent)
                .where(TaskEvent.workspace_id == workspace.id, TaskEvent.task_id.in_(ids))
                .order_by(TaskEvent.created_at.desc())
                .limit(1000)
            )
        )
        if ids
        else []
    )
    changes = defaultdict(int)
    for event in events:
        if (
            "due_date" in event.patch
            and "due_date" in event.before
            and event.patch["due_date"] != event.before["due_date"]
        ):
            changes[event.task_id] += 1
    dependencies = (
        list(
            db.scalars(
                select(Dependency)
                .where(
                    Dependency.workspace_id == workspace.id,
                    Dependency.from_task_id.in_(ids),
                    Dependency.to_task_id.in_(ids),
                    Dependency.state == "confirmed",
                )
                .limit(500)
            )
        )
        if ids
        else []
    )
    by_id = {task.id: task for task in rows}
    waiting = defaultdict(list)
    for edge in dependencies:
        # Same rule as the project graph: only done satisfies a prerequisite; a
        # cancelled prerequisite keeps the dependent waiting until a human reviews it.
        if by_id[edge.to_task_id].status != "done":
            waiting[edge.from_task_id].append(edge.to_task_id)
    evidence_ids = defaultdict(list)
    if ids:
        for task_id, evidence, source in db.execute(
            select(TaskEvidence.task_id, Evidence, SourceEvent)
            .join(Evidence, TaskEvidence.evidence_id == Evidence.id)
            .join(SourceEvent, SourceEvent.id == Evidence.source_event_id)
            .where(
                TaskEvidence.task_id.in_(ids),
                Evidence.workspace_id == workspace.id,
                SourceEvent.workspace_id == workspace.id,
                SourceEvent.project_id == project_id,
                Evidence.unavailable.is_(False),
            )
            .limit(500)
        ):
            if (
                not source.data.get("removed")
                and source.text[evidence.char_start : evidence.char_end] == evidence.quote
            ):
                evidence_ids[task_id].append(evidence.id)

    def summary(task):
        return {
            "id": task.id,
            "title": task.title,
            "owner_id": task.owner_id,
            "owner_name": people.get(task.owner_id),
            "due_date": task.due_date,
            "status": task.status,
            "version": task.version,
            "deadline_changes": changes[task.id],
            "waiting_on_task_ids": waiting[task.id],
            "evidence_ids": evidence_ids[task.id],
        }

    open_rows = [task for task in rows if task.status not in {"done", "cancelled"}]
    categories = {
        "needs_owner": [summary(task) for task in open_rows if not task.owner_id],
        "needs_due": [summary(task) for task in open_rows if not task.due_date],
        "overdue": [
            summary(task)
            for task in open_rows
            if task.due_date and task.due_date < today.isoformat()
        ],
        "blocked": [
            summary(task) for task in open_rows if task.status == "blocked" or waiting[task.id]
        ],
        "drifting": [summary(task) for task in open_rows if changes[task.id] >= 2],
    }
    proposals = list(
        db.scalars(
            select(Proposal)
            .where(
                Proposal.workspace_id == workspace.id,
                Proposal.project_id == project_id,
                Proposal.status == "pending",
            )
            .order_by(Proposal.created_at.desc())
            .limit(100)
        )
    )
    groups = defaultdict(list)
    for proposal in proposals:
        # Invalid/cross-project references never become a project preview.
        if proposal.target_id and proposal.target_id not in ids:
            continue
        groups[proposal.target_id or "new:" + proposal.id].append(proposal)
    review_queue = []
    for items in groups.values():
        fields = defaultdict(lambda: defaultdict(list))
        for proposal in items:
            for key, value in proposal.patch.items():
                fields[key][json.dumps(value, sort_keys=True, ensure_ascii=False)].append(
                    proposal.id
                )
        conflicts = [
            {
                "field": field,
                "alternatives": [
                    {"value": json.loads(value), "proposal_ids": proposal_ids}
                    for value, proposal_ids in options.items()
                ],
            }
            for field, options in fields.items()
            if len(options) > 1
        ]
        review_queue.append(
            {
                "target_id": items[0].target_id,
                "proposal_ids": [item.id for item in items],
                "titles": [item.title for item in items],
                "conflicts": conflicts,
                "requires_review": True,
            }
        )
    workload_counts = defaultdict(lambda: {"open": 0, "blocked": 0, "overdue": 0})
    for task in open_rows:
        values = workload_counts[task.owner_id]
        values["open"] += 1
        values["blocked"] += int(task.status == "blocked" or bool(waiting[task.id]))
        values["overdue"] += int(bool(task.due_date and task.due_date < today.isoformat()))
    workload = [
        {"owner_id": owner_id, "owner_name": people.get(owner_id), "counts": values}
        for owner_id, values in workload_counts.items()
    ]
    drafts = []
    for task in open_rows:
        reasons = []
        if not task.owner_id:
            reasons.append("NEEDS_OWNER")
        if not task.due_date:
            reasons.append("NEEDS_DUE")
        if task.due_date and task.due_date < today.isoformat():
            reasons.append("OVERDUE")
        if task.status == "blocked" or waiting[task.id]:
            reasons.append("BLOCKED")
        if changes[task.id] >= 2:
            reasons.append("DEADLINE_DRIFT")
        if reasons:
            owner = people.get(task.owner_id) or "nhóm"
            draft = f"BẢN NHÁP — {owner} vui lòng xác nhận tình trạng, người phụ trách và mốc tiếp theo của việc “{task.title}”."
            if task.due_date:
                draft += f" Hạn đang ghi nhận: {task.due_date}."
            draft += " Chưa gửi thông báo; không tự thay đổi hoặc hoàn thành công việc."
            drafts.append(
                {
                    "task_id": task.id,
                    "owner_id": task.owner_id,
                    "owner_name": people.get(task.owner_id),
                    "due_date": task.due_date,
                    "reasons": reasons,
                    "evidence_ids": evidence_ids[task.id],
                    "draft": draft,
                    "sent": False,
                }
            )
    return {
        **categories,
        "review_queue": review_queue,
        "workload": workload,
        "followup_drafts": drafts,
        "as_of_date": today.isoformat(),
        "limits": {
            "tasks": 100,
            "proposals": 100,
            "history_events": 1000,
            "dependencies": 500,
            "evidence": 500,
        },
        "notice": "Số lượng việc trong phạm vi truy xuất, không phải điểm năng suất, số giờ hay khả năng nhận thêm việc. Trôi hạn: ít nhất 2 lần đổi ngày thực tế trong lịch sử đã truy xuất. Mọi nhắc việc là bản nháp chưa gửi.",
    }


@router.get("/v1/projects/{project_id}/coordination")
def project_coordination(project_id: str, context=Depends(current), db=Depends(get_db)):
    return coordination(db, context, project_id)
