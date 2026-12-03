"""Durable polling worker with PostgreSQL SKIP LOCKED claims and fencing tokens."""

import time
from datetime import timedelta

from sqlalchemy import and_, or_, select

from app.config import settings
from app.db import Job, Person, SessionLocal, SourceEvent, now, uid
from app.engine import candidates, process_extraction
from app.extraction import extract_live
from app.fixtures import extract_fixture


def claim_job(db):
    stamp = now()
    job = db.scalar(
        select(Job)
        .where(
            or_(
                and_(Job.state.in_(["pending", "retry"]), Job.next_run <= stamp),
                and_(Job.state == "running", Job.lease_until < stamp),
            ),
            Job.attempts < settings.job_max_attempts,
        )
        .order_by(Job.next_run)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if not job:
        # Exhausted crashed leases are visible terminal failures, not stuck forever.
        stale = db.scalars(
            select(Job)
            .where(
                Job.state == "running",
                Job.lease_until < stamp,
                Job.attempts >= settings.job_max_attempts,
            )
            .with_for_update(skip_locked=True)
        ).all()
        for row in stale:
            row.state, row.error = "failed", "JOB_LEASE_EXHAUSTED"
        db.commit()
        return None
    job.state = "running"
    job.attempts += 1
    # Transcript extraction may use a bounded 180s multi-chunk budget.
    job.lease_until = stamp + timedelta(seconds=max(210, settings.llm_timeout_seconds + 30))
    job.lease_token = uid()
    result = job.id, job.lease_token
    db.commit()
    return result


def run_once(session_factory=SessionLocal, extractor=None):
    with session_factory() as db:
        claimed = claim_job(db)
    if not claimed:
        return False
    job_id, lease_token = claimed
    try:
        # Extraction occurs outside write transaction; canonical mutations recheck versions under lock.
        with session_factory() as db:
            job = db.get(Job, job_id)
            source = db.get(SourceEvent, job.source_event_id)
            from app.memory import conversation_memory

            shortlist = candidates(db, source)
            extraction = (
                extractor(db, source)
                if extractor
                else extract_fixture(db, source)
                if source.data.get("fixture_mode")
                else extract_live(
                    source,
                    db.scalars(
                        select(Person).where(Person.workspace_id == source.workspace_id)
                    ).all(),
                    shortlist,
                    memory=conversation_memory(db, source, shortlist),
                )
            )
        with session_factory() as db:
            from app.db import Workspace

            observed_job = db.get(Job, job_id)
            if observed_job is None:
                return True
            db.scalar(
                select(Workspace).where(Workspace.id == observed_job.workspace_id).with_for_update()
            )
            job = db.scalar(
                select(Job)
                .where(Job.id == job_id, Job.state == "running", Job.lease_token == lease_token)
                .with_for_update()
            )
            if not job:
                return True
            source = db.scalar(
                select(SourceEvent).where(SourceEvent.id == job.source_event_id).with_for_update()
            )
            # Project lock serializes matching/create across concurrent sources in same project.
            from app.db import Project

            db.scalar(
                select(Project)
                .where(Project.id == source.project_id, Project.workspace_id == source.workspace_id)
                .with_for_update()
            )
            job.result = process_extraction(db, source, extraction)
            job.state, job.error, job.lease_until = "succeeded", None, None
            db.commit()
    except Exception as exc:
        with session_factory() as db:
            from app.db import Workspace

            observed_job = db.get(Job, job_id)
            if observed_job is None:
                return True
            db.scalar(
                select(Workspace).where(Workspace.id == observed_job.workspace_id).with_for_update()
            )
            job = db.scalar(
                select(Job)
                .where(Job.id == job_id, Job.state == "running", Job.lease_token == lease_token)
                .with_for_update()
            )
            if job:
                # Error category only, never raw model/private content or provider response.
                safe = (
                    str(exc)
                    if isinstance(exc, ValueError)
                    and str(exc)
                    in {
                        "AI_UNAVAILABLE",
                        "AI_TIMEOUT",
                        "AI_PROVIDER_UNAVAILABLE",
                        "AI_INVALID_OUTPUT",
                        "FIXTURE_INPUT_NOT_ALLOWED",
                        "TRANSCRIPT_CHUNK_LIMIT",
                    }
                    else "PROCESSING_FAILED"
                )
                job.state = (
                    "retry"
                    if safe != "TRANSCRIPT_CHUNK_LIMIT" and job.attempts < settings.job_max_attempts
                    else "failed"
                )
                job.error = safe
                job.next_run = now() + timedelta(seconds=min(60, 2**job.attempts))
                job.lease_until = None
                db.commit()
    return True


def _worker_loop():
    while True:
        try:
            worked = run_once()
        except Exception:
            worked = False
        if not worked:
            time.sleep(settings.worker_poll_seconds)


def main():
    from concurrent.futures import ThreadPoolExecutor

    concurrency = max(1, settings.worker_concurrency)
    print(
        f"FOLLOWTHROUGH durable worker started (concurrency={concurrency}, no raw source logging)",
        flush=True,
    )
    if concurrency == 1:
        _worker_loop()
        return
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(_worker_loop) for _ in range(concurrency)]
        for future in futures:
            future.result()


if __name__ == "__main__":
    main()
