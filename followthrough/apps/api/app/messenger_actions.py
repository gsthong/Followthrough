"""Shared native messenger review/view/undo using canonical authority and versions.
No model calls or connector-side task store.
"""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from app.db import Proposal, Task, Workspace
from app.engine import accept_proposal
from app.workflow import scoped, undo


def apply_action(db, workspace_id, person, action, object_id, version, provider):
    try:
        object_id = str(UUID(object_id))
        version = int(version)
        if version < 0:
            raise ValueError()
    except (ValueError, TypeError):
        raise HTTPException(422, "INVALID_MESSENGER_ACTION") from None
    if person.workspace_id != workspace_id:
        raise HTTPException(403, "WORKSPACE_REQUIRED")
    db.scalar(select(Workspace).where(Workspace.id == workspace_id).with_for_update())
    if action in {"a", "r"}:
        proposal = scoped(db, Proposal, object_id, workspace_id, lock=True)
        target = scoped(db, Task, proposal.target_id, workspace_id) if proposal.target_id else None
        if person.role != "admin" and (target is None or target.owner_id != person.id):
            raise HTTPException(403, "REVIEW_AUTHORITY_REQUIRED")
        if proposal.status != "pending" or proposal.expected_version != (version or None):
            raise HTTPException(409, "VERSION_CONFLICT")
        if action == "r":
            proposal.status = "rejected"
            return {"message": "Đã bỏ qua đề xuất. Không thay đổi công việc.", "task_id": None}
        task = accept_proposal(db, proposal, provider + ":" + person.id)
        return {
            "message": (
                f"Đã duyệt: {task.title}\nID: {task.id}\nPhiên bản: {task.version}\nTrạng thái: {task.status}"
                if task
                else "Đã duyệt đề xuất có nguồn; không tạo thay đổi công việc."
            ),
            "task_id": task.id if task else None,
            "version": task.version if task else None,
        }
    if action not in {"v", "u"}:
        raise HTTPException(422, "UNKNOWN_MESSENGER_ACTION")
    task = scoped(db, Task, object_id, workspace_id, lock=action == "u")
    if action == "u":
        if person.role != "admin" and task.owner_id != person.id:
            raise HTTPException(403, "UNDO_AUTHORITY_REQUIRED")
        task = undo(db, workspace_id, task.id, version, provider + ":" + person.id)
    return {
        "message": f"{task.title}\nTrạng thái: {task.status}\nHạn: {task.due_date or 'chưa rõ'}\nID: {task.id}\nPhiên bản: {task.version}",
        "task_id": task.id,
        "version": task.version,
    }
