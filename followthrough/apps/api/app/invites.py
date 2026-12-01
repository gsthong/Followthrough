"""No-login trial workspaces: invite codes to join, personal codes to come back.

Codes are looked up by SHA-256. Invite display text is kept so members can re-share it;
personal codes are returned once and never stored in plain form.
"""

import hashlib
import secrets
from datetime import UTC, timedelta

from fastapi import HTTPException
from sqlalchemy import select

from app.auth import new_session, session_payload
from app.db import Person, Project, Workspace, WorkspaceInvite, now

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
INVITE_DAYS = 7
SESSION_HOURS = 168
MAX_PEOPLE = 30


def normalize_code(raw: str) -> str | None:
    if not isinstance(raw, str):
        return None
    code = "".join(raw.split()).replace("-", "").upper()
    if len(code) != CODE_LENGTH or any(char not in ALPHABET for char in code):
        return None
    return code


def format_code(code: str) -> str:
    return code[:4] + "-" + code[4:]


def code_hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


def clean_name(value: str, limit: int = 120) -> str:
    text = " ".join(str(value or "").split())
    if not text or len(text) > limit:
        raise HTTPException(422, "INVALID_NAME")
    return text


def aware(value):
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def issue_invite(db, workspace: Workspace, person: Person) -> tuple[WorkspaceInvite, str]:
    stamp = now()
    for active in db.scalars(
        select(WorkspaceInvite).where(
            WorkspaceInvite.workspace_id == workspace.id, WorkspaceInvite.revoked_at.is_(None)
        )
    ):
        active.revoked_at = stamp
    code = new_code()
    invite = WorkspaceInvite(
        workspace_id=workspace.id,
        code_hash=code_hash(code),
        code_display=format_code(code),
        created_by_person_id=person.id,
        expires_at=stamp + timedelta(days=INVITE_DAYS),
    )
    db.add(invite)
    db.flush()
    return invite, code


def find_invite(db, raw: str) -> WorkspaceInvite | None:
    code = normalize_code(raw)
    if code is None:
        return None
    invite = db.scalar(select(WorkspaceInvite).where(WorkspaceInvite.code_hash == code_hash(code)))
    if invite is None or invite.revoked_at is not None or aware(invite.expires_at) <= now():
        return None
    return invite


def active_invite(db, workspace_id: str) -> WorkspaceInvite | None:
    invite = db.scalar(
        select(WorkspaceInvite)
        .where(WorkspaceInvite.workspace_id == workspace_id, WorkspaceInvite.revoked_at.is_(None))
        .order_by(WorkspaceInvite.created_at.desc())
        .limit(1)
    )
    if invite is None or aware(invite.expires_at) <= now():
        return None
    return invite


def issue_personal_code(db, person: Person) -> str:
    code = new_code()
    person.personal_code_hash = code_hash(code)
    db.flush()
    return format_code(code)


def invite_json(invite: WorkspaceInvite | None) -> dict:
    return {
        "code": invite.code_display if invite else None,
        "expires_at": aware(invite.expires_at).isoformat() if invite else None,
    }


def create_public_workspace(db, workspace_name: str, display_name: str) -> dict:
    name = clean_name(workspace_name)
    admin_name = clean_name(display_name)
    workspace = Workspace(name=name, synthetic=True, kind="public_trial")
    db.add(workspace)
    db.flush()
    project = Project(workspace_id=workspace.id, name="Dự án chính")
    person = Person(
        workspace_id=workspace.id, display_name=admin_name, aliases=[admin_name], role="admin"
    )
    db.add_all([project, person])
    db.flush()
    invite, _ = issue_invite(db, workspace, person)
    personal = issue_personal_code(db, person)
    token = new_session(db, workspace, person, SESSION_HOURS)
    db.commit()
    return session_payload(db, {"workspace": workspace, "person": person}) | {
        "token": token,
        "invite": invite_json(invite),
        "personal_code": personal,
    }


def join_workspace(db, raw_code: str, display_name: str) -> dict:
    invite = find_invite(db, raw_code)
    if invite is None:
        raise HTTPException(404, "INVITE_INVALID")
    name = clean_name(display_name)
    workspace = db.get(Workspace, invite.workspace_id)
    people = db.scalars(select(Person).where(Person.workspace_id == workspace.id)).all()
    if any(person.display_name.casefold() == name.casefold() for person in people):
        raise HTTPException(409, "NAME_TAKEN")
    if len(people) >= MAX_PEOPLE:
        raise HTTPException(409, "WORKSPACE_FULL")
    person = Person(workspace_id=workspace.id, display_name=name, aliases=[name], role="member")
    db.add(person)
    db.flush()
    personal = issue_personal_code(db, person)
    token = new_session(db, workspace, person, SESSION_HOURS)
    db.commit()
    return session_payload(db, {"workspace": workspace, "person": person}) | {
        "token": token,
        "personal_code": personal,
    }


def rejoin(db, raw_personal_code: str) -> dict:
    code = normalize_code(raw_personal_code)
    person = (
        db.scalar(select(Person).where(Person.personal_code_hash == code_hash(code)))
        if code
        else None
    )
    if person is None:
        raise HTTPException(404, "PERSONAL_CODE_INVALID")
    workspace = db.get(Workspace, person.workspace_id)
    token = new_session(db, workspace, person, SESSION_HOURS)
    db.commit()
    return session_payload(db, {"workspace": workspace, "person": person}) | {"token": token}
