"""Operator-only real workspace provisioning; public demo cannot bind global tokens."""

import secrets
from datetime import timedelta
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.auth import session_payload, token_hash
from app.config import settings
from app.db import Person, Project, SessionToken, Workspace, get_db, now

router = APIRouter()


class WorkspaceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    project_name: str = Field(min_length=1, max_length=160)
    admin_name: str = Field(min_length=1, max_length=120)
    timezone: str = "Asia/Ho_Chi_Minh"
    # showcase: a live connector workspace judges join by code; members confirm new tasks.
    kind: Literal["operator", "showcase"] = "operator"


@router.post("/v1/workspaces", status_code=201)
def create_workspace(
    body: WorkspaceCreate, x_operator_token: str = Header(default=""), db=Depends(get_db)
):
    secret = settings.app_secret.get_secret_value()
    if len(secret) < 32 or not secrets.compare_digest(x_operator_token, secret):
        raise HTTPException(403, "OPERATOR_AUTH_REQUIRED")
    try:
        ZoneInfo(body.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(422, "INVALID_TIMEZONE") from None
    if not all(value.strip() for value in (body.name, body.project_name, body.admin_name)):
        raise HTTPException(422, "INVALID_WORKSPACE")
    workspace = Workspace(
        name=body.name.strip(), timezone=body.timezone, synthetic=False, kind=body.kind
    )
    db.add(workspace)
    db.flush()
    project = Project(workspace_id=workspace.id, name=body.project_name.strip())
    person = Person(
        workspace_id=workspace.id,
        display_name=body.admin_name.strip(),
        aliases=[body.admin_name.strip()],
        role="admin",
    )
    db.add_all([project, person])
    db.flush()
    token = secrets.token_urlsafe(40)
    db.add(
        SessionToken(
            token_hash=token_hash(token),
            workspace_id=workspace.id,
            person_id=person.id,
            expires_at=now() + timedelta(hours=settings.session_ttl_hours),
        )
    )
    db.commit()
    return session_payload(db, {"workspace": workspace, "person": person}) | {"token": token}
