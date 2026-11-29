"""Explicit sample-only fixture provider; exact public text allowlist."""

import json

from sqlalchemy import select

from app.config import settings
from app.db import Person, Task
from app.schemas import Candidate, Extraction, GroundedQuote, TaskPatch


def scenarios():
    try:
        return json.loads(settings.fixtures_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def fixture_step(text):
    return next(
        (step for scenario in scenarios() for step in scenario["steps"] if step["text"] == text),
        None,
    )


def extract_fixture(db, source):
    step = fixture_step(source.text)
    if not step:
        raise ValueError("FIXTURE_INPUT_NOT_ALLOWED")
    data = step["fixture"]
    tasks = db.scalars(
        select(Task).where(
            Task.workspace_id == source.workspace_id,
            Task.project_id == source.project_id,
            Task.title == data["title"],
        )
    ).all()
    people = db.scalars(select(Person).where(Person.workspace_id == source.workspace_id)).all()
    owners = (
        [
            person
            for person in people
            if data.get("owner_alias") in [person.display_name, *person.aliases]
        ]
        if data.get("owner_alias")
        else []
    )
    quote = data["quote"]
    start = source.text.find(quote)
    patch = dict(data["patch"])
    if data.get("due_date") and data["operation"] == "CREATE":
        patch["due_date"] = data["due_date"]
    return Extraction(
        items=[
            Candidate(
                operation=data["operation"],
                title=data["title"],
                target_task_id=tasks[0].id if len(tasks) == 1 else None,
                owner_ref=owners[0].id if len(owners) == 1 else None,
                deadline_raw=data.get("deadline_raw"),
                patch=TaskPatch.model_validate(patch),
                evidence=[
                    GroundedQuote(
                        source_event_id=source.id, quote=quote, start=start, end=start + len(quote)
                    )
                ],
                uncertainties=data.get("uncertainties", []),
                acceptance_state="explicit" if not data.get("uncertainties") else "unknown",
            )
        ],
        decisions=data.get("decisions", []),
    )
