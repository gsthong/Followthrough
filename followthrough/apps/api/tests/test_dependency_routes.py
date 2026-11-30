from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import create_demo
from app.db import Base, Task, TaskEvent, get_db
from app.dependency_routes import router


def test_manual_dependencies_are_versioned_cycle_safe_and_scoped():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        s = create_demo(db)
        other = create_demo(db)
        tasks = db.scalars(select(Task).where(Task.workspace_id == s["workspace"]["id"])).all()
        foreign = db.scalar(select(Task).where(Task.workspace_id == other["workspace"]["id"]))
        a, b = tasks[:2]
        ids = a.id, b.id, foreign.id
    application = FastAPI()
    application.include_router(router)

    def override():
        with factory() as db:
            yield db

    application.dependency_overrides[get_db] = override
    with TestClient(application) as client:
        client.headers["Authorization"] = "Bearer " + s["token"]
        created = client.post(
            "/v1/tasks/" + ids[0] + "/dependencies",
            json={"expected_version": 1, "depends_on_task_id": ids[1]},
        )
        assert created.status_code == 200, created.text
        assert created.json()["version"] == 2
        stale = client.post(
            "/v1/tasks/" + ids[0] + "/dependencies",
            json={"expected_version": 1, "depends_on_task_id": ids[1]},
        )
        assert stale.status_code == 409
        cycle = client.post(
            "/v1/tasks/" + ids[1] + "/dependencies",
            json={"expected_version": 1, "depends_on_task_id": ids[0]},
        )
        assert cycle.status_code == 409
        cross = client.post(
            "/v1/tasks/" + ids[1] + "/dependencies",
            json={"expected_version": 1, "depends_on_task_id": ids[2]},
        )
        assert cross.status_code == 404
        removed = client.delete(
            "/v1/tasks/" + ids[0] + "/dependencies/" + ids[1] + "?expected_version=2"
        )
        assert removed.status_code == 200 and removed.json()["version"] == 3
    with factory() as db:
        assert {
            e.operation for e in db.scalars(select(TaskEvent).where(TaskEvent.task_id == ids[0]))
        } >= {"ADD_DEPENDENCY", "REMOVE_DEPENDENCY"}
    engine.dispose()
