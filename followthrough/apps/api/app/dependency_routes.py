"""Explicit human dependency editing on canonical tasks; graph is operational, not decorative."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.auth import current
from app.db import Dependency, Project, Task, get_db
from app.workflow import add_dependency, mutate, scoped

router = APIRouter()


class DependencyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    depends_on_task_id: str


def authorized(context, task):
    if context["person"].role != "admin" and task.owner_id != context["person"].id:
        raise HTTPException(403, "DEPENDENCY_AUTHORITY_REQUIRED")


@router.post("/v1/tasks/{task_id}/dependencies")
def connect_dependency(
    task_id: str, body: DependencyInput, context=Depends(current), db=Depends(get_db)
):
    task = scoped(db, Task, task_id, context["workspace"].id, lock=True)
    authorized(context, task)
    if task.version != body.expected_version:
        raise HTTPException(409, "VERSION_CONFLICT")
    dependency = scoped(db, Task, body.depends_on_task_id, context["workspace"].id)
    if task.project_id != dependency.project_id:
        raise HTTPException(422, "INVALID_DEPENDENCY")
    existing = db.scalar(
        select(Dependency).where(
            Dependency.from_task_id == task.id,
            Dependency.to_task_id == dependency.id,
            Dependency.workspace_id == task.workspace_id,
        )
    )
    if existing:
        return {
            "task_id": task.id,
            "version": task.version,
            "depends_on_task_id": dependency.id,
            "created": False,
        }
    add_dependency(db, task.workspace_id, task.id, dependency.id)
    changed = mutate(
        db,
        task.workspace_id,
        task.id,
        task.version,
        {},
        "manual:" + context["person"].id,
        operation="ADD_DEPENDENCY",
        manual=True,
    )
    db.commit()
    return {
        "task_id": changed.id,
        "version": changed.version,
        "depends_on_task_id": dependency.id,
        "created": True,
        "notice": "Phụ thuộc đã lưu. Không tự hoàn thành, đổi hạn hay gửi thông báo ngoài.",
    }


@router.delete("/v1/tasks/{task_id}/dependencies/{prerequisite_id}")
def remove_dependency(
    task_id: str,
    prerequisite_id: str,
    expected_version: int,
    context=Depends(current),
    db=Depends(get_db),
):
    task = scoped(db, Task, task_id, context["workspace"].id, lock=True)
    authorized(context, task)
    if task.version != expected_version:
        raise HTTPException(409, "VERSION_CONFLICT")
    scoped(db, Project, task.project_id, task.workspace_id, lock=True)
    edge = db.scalar(
        select(Dependency).where(
            Dependency.workspace_id == task.workspace_id,
            Dependency.from_task_id == task.id,
            Dependency.to_task_id == prerequisite_id,
        )
    )
    if edge is None:
        raise HTTPException(404, "DEPENDENCY_NOT_FOUND")
    db.delete(edge)
    task = mutate(
        db,
        task.workspace_id,
        task.id,
        task.version,
        {},
        "manual:" + context["person"].id,
        operation="REMOVE_DEPENDENCY",
        manual=True,
    )
    db.commit()
    return {
        "task_id": task.id,
        "version": task.version,
        "removed": True,
        "notice": "Đã bỏ phụ thuộc; trạng thái blocked không tự đổi khi chưa xác nhận.",
    }
