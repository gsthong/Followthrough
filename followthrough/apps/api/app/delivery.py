"""Shared at-most-once messenger result-delivery bookkeeping (Discord/Telegram).

Delivery state lives in Job.result[<key>]: absent → not yet claimed, "inflight" →
claimed and send in progress, "sent" / "uncertain" → terminal. Terminal and inflight
jobs are filtered in SQL so a backlog of already-delivered jobs never hides new ones.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.db import Job, SourceEvent, now

# A claim older than this belongs to a crashed/killed sender. The send may or may not
# have reached the platform, so it becomes "uncertain" and is never re-sent.
STALE_CLAIM_AFTER = timedelta(minutes=5)


def undelivered(key: str):
    return Job.result[key].as_string().is_(None)


def claim(result: dict, key: str) -> dict:
    return {**result, key: "inflight", key + "_claimed_at": now().isoformat()}


def expire_stale_claims(db, provider: str, key: str, *, current=None) -> int:
    current = current or now()
    if current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    rows = db.scalars(
        select(Job)
        .join(SourceEvent, SourceEvent.id == Job.source_event_id)
        .where(SourceEvent.provider == provider, Job.result[key].as_string() == "inflight")
        .order_by(Job.next_run, Job.id)
        .with_for_update(skip_locked=True)
        .limit(500)  # Bounded cleanup; not a guarantee all stale rows are visited per tick.
    ).all()
    expired = 0
    for job in rows:
        result = dict(job.result or {})
        claimed_at = result.get(key + "_claimed_at")
        try:
            stamp = datetime.fromisoformat(claimed_at) if claimed_at else None
            if stamp is not None and stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=UTC)
        except (ValueError, TypeError):
            stamp = None
        # Claims written before claimed_at existed have no timestamp: also stale.
        if stamp is None or current - stamp >= STALE_CLAIM_AFTER:
            job.result = {**result, key: "uncertain"}
            expired += 1
    if expired:
        db.commit()
    return expired
