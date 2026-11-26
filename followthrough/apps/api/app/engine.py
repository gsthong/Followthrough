"""Evidence-grounded proposals and shared canonical resolution with hard tenant checks."""

from difflib import SequenceMatcher

from fastapi import HTTPException
from sqlalchemy import select

from app.db import Evidence, Person, Proposal, SourceEvent, Task, Workspace
from app.extraction import resolve_date
from app.workflow import add_dependency, create_task, mutate, scoped, validate_patch


def candidates(db, source):
    rows = db.scalars(
        select(Task)
        .where(Task.workspace_id == source.workspace_id, Task.project_id == source.project_id)
        .order_by(Task.updated_at.desc())
        .limit(200)
    ).all()
    # Lexical shortlist only narrows context; never silently merges by similarity.
    return sorted(
        rows,
        key=lambda task: SequenceMatcher(
            None, source.text.casefold(), task.title.casefold()
        ).ratio(),
        reverse=True,
    )[:20]


def accept_proposal(db, proposal, reviewer, correction=None):
    if proposal.status != "pending":
        raise HTTPException(409, "PROPOSAL_ALREADY_REVIEWED")
    patch = dict(proposal.patch)
    dependency_id = patch.pop("dependency_task_id", None)
    if correction:
        patch.update(validate_patch(db, proposal.workspace_id, correction))
    source_at = None
    # Removed evidence cannot authorize a later review mutation.
    for evidence_id in proposal.evidence_ids:
        checked_evidence = scoped(db, Evidence, evidence_id, proposal.workspace_id)
        checked_source = scoped(
            db, SourceEvent, checked_evidence.source_event_id, proposal.workspace_id, lock=True
        )
        db.refresh(checked_evidence)
        if checked_evidence.unavailable or checked_source.data.get("removed"):
            raise HTTPException(409, "SOURCE_REMOVED")
    if proposal.evidence_ids:
        evidence = scoped(db, Evidence, proposal.evidence_ids[0], proposal.workspace_id)
        source = scoped(db, SourceEvent, evidence.source_event_id, proposal.workspace_id)
        source_at = source.occurred_at
    actor = "review:" + reviewer
    manual_correction = not reviewer.startswith("automatic:")
    if manual_correction and proposal.target_id:
        target = scoped(db, Task, proposal.target_id, proposal.workspace_id, lock=True)
        if target.version != proposal.expected_version:
            raise HTTPException(409, "VERSION_CONFLICT")
    if proposal.operation == "CREATE":
        patch.setdefault("title", proposal.title)
        task = create_task(
            db,
            proposal.workspace_id,
            proposal.project_id,
            patch,
            actor,
            proposal.evidence_ids,
            source_at,
        )
        proposal.target_id = task.id
    elif proposal.operation in {
        "PATCH",
        "LINK_EVIDENCE",
        "COMPLETE",
        "REOPEN",
        "CANCEL",
        "PROPOSE_DEPENDENCY",
    }:
        if not proposal.target_id:
            raise HTTPException(409, "TARGET_REQUIRED")
        task = scoped(db, Task, proposal.target_id, proposal.workspace_id, lock=True)
        if task.project_id != proposal.project_id:
            raise HTTPException(409, "PROJECT_CONFLICT")
        if proposal.operation == "COMPLETE":
            patch["status"] = "done"
        elif proposal.operation == "CANCEL":
            patch["status"] = "cancelled"
        elif proposal.operation == "REOPEN":
            patch["status"] = "open"
        if proposal.operation == "PROPOSE_DEPENDENCY":
            if not dependency_id:
                raise HTTPException(422, "DEPENDENCY_TARGET_REQUIRED")
            add_dependency(
                db,
                proposal.workspace_id,
                task.id,
                dependency_id,
                proposal.evidence_ids[0] if proposal.evidence_ids else None,
            )
            patch = {"status": "blocked"}
        task = mutate(
            db,
            proposal.workspace_id,
            task.id,
            proposal.expected_version,
            patch,
            actor,
            operation=proposal.operation,
            evidence_ids=proposal.evidence_ids,
            source_at=source_at,
            manual=manual_correction,
        )
    elif proposal.operation == "ASK_CLARIFICATION":
        raise HTTPException(409, "CLARIFICATION_REQUIRED")
    else:
        task = None
    proposal.status = "accepted"
    db.flush()
    return task


def process_extraction(db, source, extraction):
    if source.data.get("removed"):
        raise ValueError("SOURCE_REMOVED")
    workspace = db.get(Workspace, source.workspace_id)
    actor = db.get(Person, source.actor_id) if source.actor_id else None
    result = {
        "proposal_ids": [],
        "task_ids": [],
        "ignored": extraction.ignored,
        "model_status": "DEMO_FIXTURE" if source.data.get("fixture_mode") else "LIVE_AI",
    }
    shortlist = {task.id: task for task in candidates(db, source)}
    people = {
        p.id: p
        for p in db.scalars(select(Person).where(Person.workspace_id == source.workspace_id))
    }
    for item in extraction.items:
        if item.operation == "NO_OP":
            result["ignored"] += 1
            continue
        # Every quote must match source ID, project, raw Unicode span exactly.
        if any(
            e.source_event_id != source.id
            or e.end > len(source.text)
            or source.text[e.start : e.end] != e.quote
            for e in item.evidence
        ):
            result["ignored"] += 1
            continue
        evidence_ids = []
        for quote in item.evidence:
            evidence = Evidence(
                workspace_id=source.workspace_id,
                source_event_id=source.id,
                quote=quote.quote,
                char_start=quote.start,
                char_end=quote.end,
            )
            db.add(evidence)
            db.flush()
            evidence_ids.append(evidence.id)
        uncertainties = list(item.uncertainties)
        patch = item.patch.model_dump(mode="json", exclude_unset=True)
        target = shortlist.get(item.target_task_id) if item.target_task_id else None
        if item.target_task_id and target is None:
            uncertainties.append("Mã công việc không nằm trong danh sách dự án được phép.")
        operation = item.operation
        if operation == "LINK_EVIDENCE":
            patch = {}
        elif patch.get("status") == "done":
            operation = "COMPLETE" if target else "ASK_CLARIFICATION"
        elif patch.get("status") == "cancelled":
            operation = "CANCEL" if target else "ASK_CLARIFICATION"
        if operation == "CREATE" and item.owner_ref is None and not patch.get("owner_id"):
            uncertainties.append("Chưa xác minh người phụ trách; không tự gán cho người gửi.")
        if item.owner_ref and item.owner_ref not in people:
            uncertainties.append("Người phụ trách chưa được xác minh trong không gian.")
        elif item.owner_ref:
            patch["owner_id"] = item.owner_ref
        # Model dates are never authority: only anchored raw source expression may set a date.
        patch.pop("due_date", None)
        if item.deadline_raw:
            if item.deadline_raw.casefold() not in source.text.casefold():
                uncertainties.append("Biểu thức thời hạn không có trong nguồn.")
            else:
                resolved, date_unknowns = resolve_date(
                    item.deadline_raw, source.occurred_at, source.timezone
                )
                uncertainties.extend(date_unknowns)
                if resolved:
                    patch["due_date"] = resolved
        if operation == "CREATE":
            exact = [
                task
                for task in shortlist.values()
                if task.title.casefold().strip() == item.title.casefold().strip()
            ]
            if len(exact) == 1:
                # Exact title alone cannot decide recurring/new instance. Review instead of merging.
                operation = "ASK_CLARIFICATION"
                target = exact[0]
                uncertainties.append(
                    "Đã có công việc cùng tên; cần xác nhận cùng cam kết hay kỳ mới."
                )
            patch["title"] = item.title
        elif operation not in {"ASK_CLARIFICATION", "NO_OP"} and target is None:
            operation = "ASK_CLARIFICATION"
            uncertainties.append("Cần xác định công việc được nhắc đến.")
        if operation == "LINK_EVIDENCE":
            patch = {}
        if patch.get("owner_id") and patch["owner_id"] not in people:
            patch.pop("owner_id")
            uncertainties.append("Người phụ trách chưa được xác minh trong không gian.")
        if target and any(key in target.manual_locks for key in patch):
            uncertainties.append("Trường đã được sửa thủ công; cần người dùng xem xét xung đột.")
        if item.dependency_task_id:
            if item.dependency_task_id not in shortlist:
                uncertainties.append("Chưa có cam kết làm tiền đề được xác minh.")
            else:
                patch["dependency_task_id"] = item.dependency_task_id
        proposal = Proposal(
            workspace_id=source.workspace_id,
            project_id=source.project_id,
            operation=operation,
            target_id=target.id if target else None,
            expected_version=target.version if target else None,
            patch=patch,
            evidence_ids=evidence_ids,
            title=item.title,
            uncertainties=uncertainties,
            reason_codes=[
                "EXACT_SOURCE_GROUNDING",
                "DEMO_FIXTURE" if source.data.get("fixture_mode") else "MODEL_PROPOSAL",
            ],
        )
        db.add(proposal)
        db.flush()
        result["proposal_ids"].append(proposal.id)
        authorized = actor and (actor.role == "admin" or (target and target.owner_id == actor.id))
        auto = (
            workspace.automation_policy != "observe"
            and not uncertainties
            and item.acceptance_state == "explicit"
            and authorized
            and operation in {"CREATE", "PATCH", "LINK_EVIDENCE"}
        )
        if auto:
            try:
                with db.begin_nested():
                    task = accept_proposal(db, proposal, "automatic:" + actor.id)
                if task:
                    result["task_ids"].append(task.id)
            except HTTPException:
                proposal.uncertainties = uncertainties + [
                    "Xung đột trạng thái; cần xác nhận trước khi thay đổi."
                ]
    return result
