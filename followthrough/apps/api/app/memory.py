"""Bounded project/thread memory for contextual commitment corrections.
No second task store or vector service: retrieve authorized source/history graph edges.
"""

from sqlalchemy import select

from app.db import SourceEvent, TaskEvent


def conversation_memory(db, source, tasks):
    query = select(SourceEvent).where(
        SourceEvent.workspace_id == source.workspace_id,
        SourceEvent.project_id == source.project_id,
        SourceEvent.id != source.id,
        SourceEvent.occurred_at <= source.occurred_at,
    )
    recent = db.scalars(query.order_by(SourceEvent.occurred_at.desc()).limit(20)).all()
    if source.thread_id:
        recent.sort(
            key=lambda row: (
                row.thread_id == source.thread_id and row.channel_id == source.channel_id
            ),
            reverse=True,
        )
    sources = []
    for row in recent:
        if row.data.get("removed"):
            continue
        sources.append(
            {
                "id": row.id,
                "provider": row.provider,
                "actor_id": row.actor_id,
                "occurred_at": row.occurred_at.isoformat(),
                "thread_id": row.thread_id,
                "text": row.text[:1600],
            }
        )
        if len(sources) >= 10:
            break
    task_ids = [task.id for task in tasks]
    history = (
        db.scalars(
            select(TaskEvent)
            .where(
                TaskEvent.workspace_id == source.workspace_id,
                TaskEvent.task_id.in_(task_ids),
                TaskEvent.created_at <= source.received_at,
            )
            .order_by(TaskEvent.created_at.desc())
            .limit(30)
        ).all()
        if task_ids
        else []
    )
    return {
        "sources": list(reversed(sources)),
        "task_history": [
            {
                "task_id": row.task_id,
                "operation": row.operation,
                "version": row.new_version,
                "patch": row.patch,
                "before": row.before,
                "actor": row.actor,
                "evidence_ids": row.evidence_ids,
            }
            for row in reversed(history)
        ],
    }
