"""Canonical project graph and deterministic, non-optimal execution guidance.

Dependency from_task depends on to_task. Done satisfies a prerequisite; cancelled
requires review and never silently unlocks work. No duration/critical-path claims.
"""

import heapq
import json
from collections import defaultdict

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
    TaskEvidence,
    get_db,
)
from app.workflow import scoped

router = APIRouter()


def build_graph(db, context, project_id):
    workspace_id = context["workspace"].id
    project = scoped(db, Project, project_id, workspace_id)
    tasks = list(
        db.scalars(
            select(Task)
            .where(Task.workspace_id == workspace_id, Task.project_id == project_id)
            .order_by(Task.updated_at.desc(), Task.id)
            .limit(100)
        )
    )
    by_id = {task.id: task for task in tasks}
    ids = set(by_id)
    nodes = [
        {
            "id": task.id,
            "type": "task",
            "label": task.title,
            "status": task.status,
            "due_date": task.due_date,
            "version": task.version,
        }
        for task in tasks
    ]
    edges = []
    people = {
        person.id: person
        for person in db.scalars(
            select(Person)
            .where(
                Person.workspace_id == workspace_id,
                Person.id.in_({task.owner_id for task in tasks if task.owner_id}),
            )
            .limit(100)
        )
    }
    nodes.extend(
        {"id": person.id, "type": "person", "label": person.display_name}
        for person in people.values()
    )
    edges.extend(
        {"source": task.id, "target": task.owner_id, "type": "assigned_to"}
        for task in tasks
        if task.owner_id in people
    )
    dependencies = (
        list(
            db.scalars(
                select(Dependency)
                .join(Task, Dependency.from_task_id == Task.id)
                .where(
                    Dependency.workspace_id == workspace_id,
                    Task.workspace_id == workspace_id,
                    Task.project_id == project_id,
                    Dependency.from_task_id.in_(ids),
                    Dependency.state == "confirmed",
                )
                .order_by(Dependency.id)
                .limit(201)
            )
        )
        if ids
        else []
    )
    dependencies_truncated = len(dependencies) > 200
    dependencies = dependencies[:200]
    prerequisites = defaultdict(list)
    dependents = defaultdict(set)
    # Never claim ready/complete ordering when unseen dependency rows may exist.
    unresolved = set(ids) if dependencies_truncated else set()
    for dependency in dependencies:
        if dependency.to_task_id not in ids:
            # Out-of-window references are not retrieved across project/tenant boundaries.
            unresolved.add(dependency.from_task_id)
            continue
        prerequisites[dependency.from_task_id].append(dependency.to_task_id)
        dependents[dependency.to_task_id].add(dependency.from_task_id)
        edges.append(
            {
                "source": dependency.from_task_id,
                "target": dependency.to_task_id,
                "type": "depends_on",
            }
        )
    source_ids, supported = set(), set()
    if ids:
        rows = db.execute(
            select(TaskEvidence.task_id, Evidence, SourceEvent)
            .join(Evidence, TaskEvidence.evidence_id == Evidence.id)
            .join(SourceEvent, SourceEvent.id == Evidence.source_event_id)
            .where(
                TaskEvidence.task_id.in_(ids),
                Evidence.workspace_id == workspace_id,
                SourceEvent.workspace_id == workspace_id,
                SourceEvent.project_id == project_id,
                Evidence.unavailable.is_(False),
            )
            .order_by(SourceEvent.occurred_at.desc())
            .limit(500)
        ).all()
        pairs = set()
        for task_id, evidence, source in rows:
            if (
                source.data.get("removed")
                or source.text[evidence.char_start : evidence.char_end] != evidence.quote
            ):
                continue
            if source.id not in source_ids and len(source_ids) >= 100:
                continue
            if source.id not in source_ids:
                source_ids.add(source.id)
                nodes.append(
                    {"id": source.id, "type": "source", "label": f"{source.provider} · {source.id}"}
                )
            if (task_id, source.id) not in pairs:
                edges.append({"source": task_id, "target": source.id, "type": "supported_by"})
                pairs.add((task_id, source.id))
            supported.add(task_id)
    proposals = list(
        db.scalars(
            select(Proposal)
            .where(
                Proposal.workspace_id == workspace_id,
                Proposal.project_id == project_id,
                Proposal.status == "pending",
            )
            .order_by(Proposal.created_at.desc())
            .limit(100)
        )
    )
    conflicts = []
    values = defaultdict(lambda: defaultdict(list))
    for proposal in proposals:
        if proposal.target_id and proposal.target_id not in ids:
            continue
        nodes.append(
            {
                "id": proposal.id,
                "type": "proposal",
                "label": proposal.title,
                "status": proposal.status,
            }
        )
        if proposal.target_id:
            edges.append(
                {"source": proposal.id, "target": proposal.target_id, "type": "proposes_change"}
            )
            for field, value in proposal.patch.items():
                values[(proposal.target_id, field)][
                    json.dumps(value, sort_keys=True, ensure_ascii=False)
                ].append(proposal.id)
    for (task_id, field), alternatives in values.items():
        if len(alternatives) > 1:
            conflicts.append(
                {
                    "task_id": task_id,
                    "field": field,
                    "alternatives": [
                        {"value": json.loads(value), "proposal_ids": proposals}
                        for value, proposals in alternatives.items()
                    ],
                    "requires_review": True,
                }
            )
    open_ids = {task.id for task in tasks if task.status not in {"done", "cancelled"}}
    blocked = {
        task_id
        for task_id in open_ids
        if by_id[task_id].status == "blocked"
        or task_id in unresolved
        or any(by_id[prerequisite].status != "done" for prerequisite in prerequisites[task_id])
    }
    ready = open_ids - blocked
    cycles, seen_cycles = [], set()

    # Three-state DFS prevents repeated exponential traversal of shared DAG subtrees.
    color = {}

    def visit(node, path):
        if color.get(node) == 1:
            cycle = path[path.index(node) :] + [node]
            key = tuple(sorted(set(cycle)))
            if key not in seen_cycles:
                seen_cycles.add(key)
                cycles.append(cycle)
            return
        if color.get(node) == 2:
            return
        color[node] = 1
        for prerequisite in prerequisites[node]:
            if prerequisite in open_ids:
                visit(prerequisite, path + [node])
        color[node] = 2

    for task_id in sorted(open_ids):
        visit(task_id, [])
    chains = []
    for task_id in sorted(blocked):
        chain, current, visited = [task_id], task_id, {task_id}
        reason = "TASK_MARKED_BLOCKED"
        for _ in range(100):
            if current in unresolved:
                reason = "PREREQUISITE_OUTSIDE_RETRIEVED_SCOPE"
                break
            pending = sorted(
                value for value in prerequisites[current] if by_id[value].status != "done"
            )
            if not pending:
                break
            current = pending[0]
            chain.append(current)
            if current in visited:
                reason = "DEPENDENCY_CYCLE"
                break
            visited.add(current)
            if by_id[current].status == "cancelled":
                reason = "CANCELLED_PREREQUISITE_REQUIRES_REVIEW"
                break
            reason = "WAITING_ON_PREREQUISITE"
        chains.append({"task_id": task_id, "chain": chain, "reason": reason})
    # Kahn frontier: due date first, then direct unblock count. Not an optimal schedule.
    indegree = {
        task_id: sum(prerequisite in open_ids for prerequisite in prerequisites[task_id])
        for task_id in open_ids
    }
    permanently_blocked = {
        task_id
        for task_id in open_ids
        if by_id[task_id].status == "blocked"
        or task_id in unresolved
        or any(by_id[prerequisite].status == "cancelled" for prerequisite in prerequisites[task_id])
    }

    def priority(task_id):
        return (by_id[task_id].due_date or "9999-12-31", -len(dependents[task_id]), task_id)

    queue = [
        priority(task_id)
        for task_id in open_ids
        if indegree[task_id] == 0 and task_id not in permanently_blocked
    ]
    heapq.heapify(queue)
    order = []
    while queue:
        due_date, negative_count, task_id = heapq.heappop(queue)
        order.append(
            {
                "task_id": task_id,
                "reasons": ["DEPENDENCIES_BEFORE_DEPENDENTS", "DUE_DATE_THEN_DIRECT_UNBLOCK_COUNT"],
                "ready_now": task_id in ready,
            }
        )
        for dependent in sorted(dependents[task_id] & open_ids):
            indegree[dependent] -= 1
            if indegree[dependent] == 0 and dependent not in permanently_blocked:
                heapq.heappush(queue, priority(dependent))
    return {
        "project": {"id": project.id, "name": project.name},
        "nodes": nodes,
        "edges": edges,
        "analysis": {
            "ready_task_ids": sorted(ready),
            "blocked_task_ids": sorted(blocked),
            "blocker_chains": chains,
            "recommended_order": order,
            "cycles": cycles,
            "conflicts": conflicts,
            "orphan_task_ids": sorted(ids - supported),
        },
        "limits": {
            "tasks": 100,
            "dependencies": 200,
            "sources": 100,
            "proposals": 100,
            "evidence_rows": 500,
            "dependencies_truncated": dependencies_truncated,
        },
        "notice": "Đồ thị dùng dữ liệu canonical trong phạm vi giới hạn. Hướng depends_on: việc phụ thuộc → tiền đề. Chỉ tiền đề done được coi đã đáp ứng; cancelled cần xem xét. Thứ tự gợi ý dùng hạn trước rồi số việc trực tiếp được mở khóa, không phải lịch tối ưu hay đường găng (chưa có thời lượng). Không tự thực thi hay thay đổi dữ liệu.",
    }


@router.get("/v1/projects/{project_id}/graph")
def project_graph(project_id: str, context=Depends(current), db=Depends(get_db)):
    return build_graph(db, context, project_id)
