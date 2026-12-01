import re
from datetime import timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth import create_demo, token_hash
from app.db import Base, Person, SessionToken, Task, Workspace, WorkspaceInvite, now
from app.invites import (
    create_public_workspace,
    find_invite,
    issue_invite,
    join_workspace,
    normalize_code,
    rejoin,
)

CODE = re.compile(r"^[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}$")


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(engine, expire_on_commit=False)() as session:
        yield session


def as_aware(value):
    from datetime import UTC

    return value if value.tzinfo else value.replace(tzinfo=UTC)


def test_create_public_workspace_empty_with_invite(db):
    result = create_public_workspace(db, "  Nhóm giám khảo ", " Lan ")
    workspace = db.get(Workspace, result["workspace"]["id"])
    assert result["kind"] == "public_trial" and workspace.kind == "public_trial"
    assert workspace.synthetic is True and workspace.name == "Nhóm giám khảo"
    assert result["project"]["name"] == "Dự án chính"
    assert db.scalars(select(Task).where(Task.workspace_id == workspace.id)).all() == []
    people = db.scalars(select(Person).where(Person.workspace_id == workspace.id)).all()
    assert [(p.display_name, p.role) for p in people] == [("Lan", "admin")]
    assert CODE.match(result["invite"]["code"]) and CODE.match(result["personal_code"])
    invite = db.scalar(select(WorkspaceInvite).where(WorkspaceInvite.workspace_id == workspace.id))
    assert invite.code_hash != result["invite"]["code"].replace("-", "")
    session = db.get(SessionToken, token_hash(result["token"]))
    assert session and session.person_id == people[0].id
    assert as_aware(session.expires_at) > now() + timedelta(hours=167)


def test_join_creates_member_and_session(db):
    created = create_public_workspace(db, "Nhóm", "Lan")
    joined = join_workspace(db, created["invite"]["code"], "Minh")
    assert joined["workspace"]["id"] == created["workspace"]["id"]
    assert joined["person"]["display_name"] == "Minh" and joined["person"]["role"] == "member"
    assert joined["person"]["id"] != created["person"]["id"]
    session = db.get(SessionToken, token_hash(joined["token"]))
    assert session.person_id == joined["person"]["id"]
    assert CODE.match(joined["personal_code"])


def test_join_name_taken_and_rejoin(db):
    created = create_public_workspace(db, "Nhóm", "Chủ")
    first = join_workspace(db, created["invite"]["code"], "Lan")
    with pytest.raises(HTTPException) as taken:
        join_workspace(db, created["invite"]["code"], " lan ")
    assert taken.value.status_code == 409 and taken.value.detail == "NAME_TAKEN"
    back = rejoin(db, first["personal_code"].lower().replace("-", " "))
    assert back["person"]["id"] == first["person"]["id"] and back["token"] != first["token"]
    session = db.get(SessionToken, token_hash(back["token"]))
    assert as_aware(session.expires_at) > now() + timedelta(hours=167)
    with pytest.raises(HTTPException) as wrong:
        rejoin(db, "AAAA-AAAA")
    assert wrong.value.status_code == 404 and wrong.value.detail == "PERSONAL_CODE_INVALID"


def test_personal_code_not_stored_plain(db):
    created = create_public_workspace(db, "Nhóm", "Lan")
    person = db.get(Person, created["person"]["id"])
    plain = {created["personal_code"], created["personal_code"].replace("-", "")}
    values = {str(getattr(person, column.key)) for column in Person.__table__.columns}
    assert not plain & values and person.personal_code_hash


def test_code_normalization(db):
    created = create_public_workspace(db, "Nhóm", "Lan")
    code = created["invite"]["code"]
    assert normalize_code(code.lower()) == code.replace("-", "")
    assert normalize_code(" " + code[:4] + " " + code[5:] + " ") == code.replace("-", "")
    assert normalize_code("ABC") is None and normalize_code("IIII-OOOO") is None
    for index, variant in enumerate([code.lower(), code.replace("-", " "), code.replace("-", "")]):
        assert (
            join_workspace(db, variant, f"Người {index}")["workspace"]["id"]
            == created["workspace"]["id"]
        )


def test_invalid_expired_revoked_all_404(db):
    created = create_public_workspace(db, "Nhóm", "Lan")
    old = created["invite"]["code"]
    workspace = db.get(Workspace, created["workspace"]["id"])
    admin = db.get(Person, created["person"]["id"])
    invite = find_invite(db, old)
    invite.expires_at = now() - timedelta(minutes=1)
    db.commit()
    with pytest.raises(HTTPException) as expired:
        join_workspace(db, old, "Minh")
    _, fresh = issue_invite(db, workspace, admin)
    assert find_invite(db, old) is None and find_invite(db, fresh)
    for code in ["ZZZZ-ZZZZ", old]:
        with pytest.raises(HTTPException) as denied:
            join_workspace(db, code, "Minh")
        assert denied.value.status_code == 404 and denied.value.detail == "INVITE_INVALID"
    assert expired.value.status_code == 404 and expired.value.detail == "INVITE_INVALID"


def test_workspace_full_409(db):
    created = create_public_workspace(db, "Nhóm", "Chủ")
    for index in range(29):
        join_workspace(db, created["invite"]["code"], f"Thành viên {index}")
    with pytest.raises(HTTPException) as full:
        join_workspace(db, created["invite"]["code"], "Người thứ 31")
    assert full.value.status_code == 409 and full.value.detail == "WORKSPACE_FULL"


def test_demo_workspace_has_no_invite(db):
    demo = create_demo(db)
    assert demo["kind"] == "demo"
    assert db.scalars(select(WorkspaceInvite)).all() == []
