"""Explicit Google Calendar OAuth for one configured calendar; secrets stay server-side."""

import hashlib
import json
import os
import secrets
import time
from pathlib import Path
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.auth import current
from app.db import ExternalMapping, IntegrationConnection, Outbox, Project, Task, get_db
from app.integration_bridge import admin
from app.workflow import scoped

router = APIRouter()
PROVIDER = "google_calendar"


def secret_path(workspace_id):
    from uuid import UUID

    return Path(os.getenv("GOOGLE_TOKEN_DIRECTORY", "/run/followthrough-google")) / (
        str(UUID(workspace_id)) + ".json"
    )


def save_tokens(workspace_id, data):
    path = secret_path(workspace_id)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    import tempfile

    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".oauth-")
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporary, path)
    path.chmod(0o600)


def oauth_settings():
    values = [
        os.getenv(k, "").strip()
        for k in [
            "GOOGLE_CLIENT_ID",
            "GOOGLE_CLIENT_SECRET",
            "GOOGLE_REDIRECT_URI",
            "GOOGLE_CALENDAR_ID",
        ]
    ]
    if not all(values):
        raise HTTPException(503, "GOOGLE_CALENDAR_SETUP_REQUIRED")
    if len(values[3]) > 120:
        raise HTTPException(422, "CALENDAR_DESTINATION_TOO_LONG")
    from urllib.parse import urlsplit

    url = urlsplit(values[2])
    if url.scheme != "https" and not (
        url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1"}
    ):
        raise HTTPException(503, "INVALID_GOOGLE_REDIRECT")
    return values


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: str
    consent_to_process: bool


@router.post("/v1/integrations/google-calendar/oauth/start")
def start(body: Start, context=Depends(current), db=Depends(get_db)):
    admin(context)
    if context["workspace"].synthetic:
        raise HTTPException(403, "DEMO_EXTERNAL_ACTION_FORBIDDEN")
    if not body.consent_to_process:
        raise HTTPException(403, "CONSENT_REQUIRED")
    scoped(db, Project, body.project_id, context["workspace"].id)
    client, _, redirect, calendar = oauth_settings()
    if calendar == "primary":
        raise HTTPException(422, "DEDICATED_CALENDAR_REQUIRED")
    connection = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.provider == PROVIDER,
            IntegrationConnection.external_workspace_id == calendar,
        )
    )
    if connection and connection.workspace_id != context["workspace"].id:
        raise HTTPException(409, "CALENDAR_ALREADY_BOUND")
    if connection is None:
        connection = IntegrationConnection(
            workspace_id=context["workspace"].id, provider=PROVIDER, external_workspace_id=calendar
        )
        db.add(connection)
    state = secrets.token_urlsafe(40)
    verifier = secrets.token_urlsafe(64)
    path = secret_path(context["workspace"].id)
    existing_tokens = json.loads(path.read_text()) if path.exists() else {}
    save_tokens(context["workspace"].id, {**existing_tokens, "verifier": verifier})
    connection.config = {
        "project_id": body.project_id,
        "calendar_id": calendar,
        "write_authorized": False,
        "state_hash": hashlib.sha256(state.encode()).hexdigest(),
        "state_until": time.time() + 600,
        "person_id": context["person"].id,
    }
    connection.status = "setup_required"
    db.commit()
    import base64

    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    return {
        "authorization_url": "https://accounts.google.com/o/oauth2/v2/auth?"
        + urlencode(
            {
                "client_id": client,
                "redirect_uri": redirect,
                "response_type": "code",
                "scope": "https://www.googleapis.com/auth/calendar.events https://www.googleapis.com/auth/calendar.calendars.readonly",
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "access_type": "offline",
                "prompt": "consent",
            }
        )
    }


@router.get("/v1/integrations/google-calendar/oauth/callback")
async def callback(
    state: str = "", code: str = "", error: str = "", context=Depends(current), db=Depends(get_db)
):
    admin(context)
    client, secret, redirect, _ = oauth_settings()
    connection = db.scalar(
        select(IntegrationConnection)
        .where(
            IntegrationConnection.workspace_id == context["workspace"].id,
            IntegrationConnection.provider == PROVIDER,
        )
        .with_for_update()
    )
    config = dict(connection.config or {}) if connection else {}
    if (
        not connection
        or config.get("person_id") != context["person"].id
        or config.get("state_until", 0) < time.time()
        or not secrets.compare_digest(
            config.get("state_hash", ""), hashlib.sha256(state.encode()).hexdigest()
        )
    ):
        raise HTTPException(403, "INVALID_OAUTH_STATE")
    connection.config = {k: v for k, v in config.items() if not k.startswith("state_")}
    db.commit()
    if error or not code:
        raise HTTPException(400, "GOOGLE_CONSENT_NOT_GRANTED")
    try:
        stored = json.loads(secret_path(connection.workspace_id).read_text())
        async with httpx.AsyncClient(
            timeout=20, trust_env=False, follow_redirects=False
        ) as transport:
            response = await transport.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": client,
                    "client_secret": secret,
                    "redirect_uri": redirect,
                    "grant_type": "authorization_code",
                    "code": code,
                    "code_verifier": stored["verifier"],
                },
            )
            if response.status_code != 200 or len(response.content) > 65536:
                raise ValueError()
            tokens = response.json()
        if not tokens.get("access_token") or not tokens.get("refresh_token"):
            raise ValueError()
        tokens["expires_at"] = time.time() + int(tokens.get("expires_in", 3600))
        save_tokens(connection.workspace_id, tokens)
        adapter = await get_calendar_client(connection)
        try:
            await adapter.verify()
        finally:
            await adapter.aclose()
    except Exception:
        raise HTTPException(503, "GOOGLE_CALENDAR_VERIFY_FAILED") from None
    connection.config = {**connection.config, "write_authorized": True}
    connection.status = "connected"
    db.commit()
    return {
        "provider": PROVIDER,
        "status": "connected",
        "notice": "Đã cấp quyền lịch riêng. Chỉ project đã chọn được đồng bộ; không tự gửi lời mời.",
    }


async def get_calendar_client(connection):
    from followthrough_connectors.google_calendar import GoogleCalendarClient

    client, secret, _, _ = oauth_settings()
    tokens = json.loads(secret_path(connection.workspace_id).read_text())
    if tokens.get("expires_at", 0) < time.time() + 60:
        async with httpx.AsyncClient(
            timeout=15, trust_env=False, follow_redirects=False
        ) as transport:
            response = await transport.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": client,
                    "client_secret": secret,
                    "refresh_token": tokens["refresh_token"],
                    "grant_type": "refresh_token",
                },
            )
            if response.status_code != 200 or len(response.content) > 65536:
                raise ValueError("GOOGLE_REFRESH_FAILED")
            updated = response.json()
        if not updated.get("access_token"):
            raise ValueError("GOOGLE_REFRESH_FAILED")
        tokens = {
            **tokens,
            **updated,
            "expires_at": time.time() + int(updated.get("expires_in", 3600)),
        }
        save_tokens(connection.workspace_id, tokens)
    return GoogleCalendarClient(tokens["access_token"], connection.config["calendar_id"])


@router.get("/v1/projects/{project_id}/sync-status")
def sync_status(project_id: str, context=Depends(current), db=Depends(get_db)):
    workspace = context["workspace"].id
    scoped(db, Project, project_id, workspace)
    connections = {
        c.provider: c
        for c in db.scalars(
            select(IntegrationConnection).where(
                IntegrationConnection.workspace_id == workspace,
                IntegrationConnection.provider.in_(["trello", PROVIDER]),
            )
        )
        if c.config.get("project_id") == project_id
    }
    tasks = db.scalars(
        select(Task)
        .where(Task.workspace_id == workspace, Task.project_id == project_id)
        .order_by(Task.updated_at.desc())
        .limit(100)
    ).all()
    result = []
    for task in tasks:
        destinations = []
        for provider in ["trello", PROVIDER]:
            mapping = db.scalar(
                select(ExternalMapping).where(
                    ExternalMapping.workspace_id == workspace,
                    ExternalMapping.task_id == task.id,
                    ExternalMapping.provider == provider,
                )
            )
            out = db.scalar(
                select(Outbox)
                .where(
                    Outbox.workspace_id == workspace,
                    Outbox.task_id == task.id,
                    Outbox.provider == provider,
                )
                .order_by(Outbox.version.desc(), Outbox.id.desc())
                .limit(1)
            )
            state = (
                "setup_required"
                if provider not in connections
                else connections[provider].status
                if connections[provider].status != "connected"
                else "synced"
                if mapping and mapping.last_synced_version >= task.version
                else out.state
                if out
                else "pending"
                if task.due_date or provider == "trello"
                else "no_due_date"
            )
            destinations.append(
                {
                    "provider": provider,
                    "state": state,
                    "external_url": mapping.external_url if mapping else None,
                    "version": mapping.last_synced_version if mapping else None,
                    "error": out.error if out else None,
                }
            )
        result.append(
            {
                "task_id": task.id,
                "title": task.title,
                "status": task.status,
                "version": task.version,
                "owner_id": task.owner_id,
                "due_date": task.due_date,
                "destinations": destinations,
            }
        )
    return {
        "project_id": project_id,
        "providers": [
            {
                "provider": p,
                "status": connections[p].status if p in connections else "setup_required",
                "write_authorized": bool(
                    p in connections and connections[p].config.get("write_authorized")
                ),
                "last_error": None,
            }
            for p in ["trello", PROVIDER]
        ],
        "tasks": result,
        "limits": {"tasks": 100},
        "notice": "Mỗi đích có trạng thái riêng. Không coi toàn chuỗi thành công khi một đích còn lỗi/chưa kết nối. Số việc không phải điểm đánh giá năng lực.",
    }
