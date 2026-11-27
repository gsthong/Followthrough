"""Measured synthetic fixture lifecycle regression, NOT a live-AI benchmark.
Run from apps/api: uv run python ../../scripts/evaluate.py
No external provider calls. Fresh isolated SQLite for each authored scenario.
"""
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from app.auth import create_demo
from app.db import Base, Evidence, Job, Task, Workspace
from app.engine import accept_proposal
from app.fixtures import scenarios
from app.ingestion import enqueue
from app.schemas import IngestInput
from app.worker import run_once
from app.db import Proposal


def main():
    records = []
    for scenario in scenarios():
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        factory = sessionmaker(engine, expire_on_commit=False)
        with factory() as db:
            session = create_demo(db)
            baseline = len(db.scalars(select(Task)).all())
        canonical_ids = set()
        for index, step in enumerate(scenario["steps"]):
            start = time.perf_counter()
            with factory() as db:
                from app.db import Person
                actor = db.scalar(select(Person).where(Person.workspace_id == session["workspace"]["id"], Person.display_name == step["actor_alias"]))
                body = IngestInput(project_id=session["project"]["id"], text=step["text"], occurred_at=step["occurred_at"], actor_id=actor.id, source_type=step["source_type"], consent_to_process=True, fixture_mode=True, external_event_id=f"evaluation-{index}")
                submitted = enqueue(db, db.get(Workspace, session["workspace"]["id"]), body)
                db.commit()
            run_once(factory)
            with factory() as db:
                job = db.get(Job, submitted["job_id"])
                assert job.state == "succeeded", job.error
                proposals = [db.get(Proposal, pid) for pid in job.result["proposal_ids"]]
                operations = [p.operation for p in proposals]
                actual = operations[0] if operations else "NO_OP"
                for p in proposals:
                    if p.status == "pending" and p.operation != "ASK_CLARIFICATION":
                        task = accept_proposal(db, p, session["person"]["id"])
                        if task: canonical_ids.add(task.id)
                db.commit()
                grounded = all(e.quote and e.quote == step["text"][e.char_start:e.char_end] for e in db.scalars(select(Evidence).where(Evidence.source_event_id == submitted["source_event_id"])))
                created = len(db.scalars(select(Task)).all()) - baseline
                records.append({"scenario": scenario["id"], "step": index+1, "expected_operation": step["expected_operation"], "actual_operation": actual, "operation_match": actual == step["expected_operation"], "grounded": grounded, "task_count": created, "latency_ms": round((time.perf_counter()-start)*1000,2), "mode": "DEMO_FIXTURE"})
        if scenario["id"] == "payment-api-lifecycle":
            with factory() as db:
                task = db.scalar(select(Task).where(Task.title == "Hoàn thiện tài liệu API thanh toán"))
                assert task and task.status == "done" and task.due_date == "2026-11-29"
                assert len(canonical_ids) == 1
        engine.dispose()
    output = {"mode": "DEMO_FIXTURE_REGRESSION", "synthetic": True, "scenario_count": len(scenarios()), "event_count": len(records), "operation_matches": sum(r["operation_match"] for r in records), "grounded_events": sum(r["grounded"] for r in records), "predictions": records, "live_llm_benchmark": "NOT_RUN", "baselines": {"B0": "NOT_RUN", "B1": "NOT_RUN", "B2": "NOT_RUN"}, "limitations": "Seven exact authored sample events across three scenarios, not independent semantic generalization. Fixture engine uses authored expectations. This verifies durable lifecycle mechanics, not AI extraction accuracy. Real LLM comparisons and120–200case benchmark remain pending credentials and independently labeled dataset."}
    target = ROOT / "evaluation"
    target.mkdir(exist_ok=True)
    (target/"results.json").write_text(json.dumps(output,ensure_ascii=False,indent=2)+"\n")
    (target/"metrics.md").write_text(f"# Synthetic fixture lifecycle regression\n\nMode: DEMO_FIXTURE, not liveAI.\n\n{output['operation_matches']}/{len(records)} expected operations; {output['grounded_events']}/{len(records)} source-grounded events. One canonical UUID persisted across five lifecycle steps, final done/date2026-11-29 asserted.\n\n{output['limitations']}\n")
    print(json.dumps({k:v for k,v in output.items() if k!='predictions'},ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
