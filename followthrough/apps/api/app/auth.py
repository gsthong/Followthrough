"""Opaque expiring sessions bound to one isolated fictional workspace."""

import hashlib
import secrets
from datetime import UTC, timedelta

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from app.config import settings
from app.db import Person, Project, SessionToken, Workspace, get_db, now
from app.serialize import workspace_json
from app.workflow import create_task

bearer = HTTPBearer(auto_error=False)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def current(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db=Depends(get_db)):
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(401, "AUTH_REQUIRED")
    session = db.get(SessionToken, token_hash(credentials.credentials))
    expires = (
        session.expires_at.replace(tzinfo=UTC)
        if session and session.expires_at.tzinfo is None
        else session.expires_at
        if session
        else None
    )
    if session is None or expires <= now():
        raise HTTPException(401, "SESSION_EXPIRED")
    person = db.get(Person, session.person_id)
    workspace = db.get(Workspace, session.workspace_id)
    if not workspace or not person or person.workspace_id != workspace.id:
        raise HTTPException(401, "AUTH_REQUIRED")
    return {"workspace": workspace, "person": person, "session": session}


def seed(db, workspace, project, people):
    for title, owner, status in [
        ("Chuẩn bị agenda buổi họp", people[0], "open"),
        ("Rà soát giao diện bản thử", people[1], "in_progress"),
        ("Xác nhận dữ liệu thử nghiệm", people[2], "blocked"),
    ]:
        create_task(
            db,
            workspace.id,
            project.id,
            {
                "title": title,
                "owner_id": owner.id,
                "status": status,
                "description": "Dữ liệu mẫu hư cấu; không phải kết quả AI trực tiếp.",
            },
            "seed:DEMO_FIXTURE",
        )


def create_demo(db):
    workspace = Workspace(name="Không gian mẫu FOLLOWTHROUGH", synthetic=True, kind="demo")
    db.add(workspace)
    db.flush()
    project = Project(workspace_id=workspace.id, name="Đồ án nhóm")
    people = [
        Person(
            workspace_id=workspace.id,
            display_name=name,
            aliases=[name, name.lower()],
            role="admin" if name == "Bảo" else "member",
        )
        for name in ("Bảo", "An", "Tuấn")
    ]
    db.add_all([project, *people])
    db.flush()
    seed(db, workspace, project, people)
    token = new_session(db, workspace, people[0], settings.session_ttl_hours)
    db.commit()
    return session_payload(db, {"workspace": workspace, "person": people[0]}) | {"token": token}


def new_session(db, workspace, person, hours):
    token = secrets.token_urlsafe(40)
    db.add(
        SessionToken(
            token_hash=token_hash(token),
            workspace_id=workspace.id,
            person_id=person.id,
            expires_at=now() + timedelta(hours=hours),
        )
    )
    return token


def session_payload(db, context):
    workspace, person = context["workspace"], context["person"]
    project = db.scalar(select(Project).where(Project.workspace_id == workspace.id).limit(1))
    return {
        "workspace": workspace_json(workspace),
        "project": {"id": project.id, "name": project.name},
        "person": {"id": person.id, "display_name": person.display_name, "role": person.role},
        "synthetic": workspace.synthetic,
        "kind": workspace.kind,
    }
