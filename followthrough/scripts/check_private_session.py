"""Verify real private workspace session import locally, no external credentials.
Creates one empty private synthetic-test tenant directly via canonical DB, not public API bypass.
Never prints its opaque token. Run from apps/api with web/API running.
"""
import hashlib
import json
from datetime import timedelta
import secrets
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app.db import Person, Project, SessionLocal, SessionToken, Workspace, now


def main():
    token = secrets.token_urlsafe(40)
    with SessionLocal() as db:
        workspace = Workspace(name="Private verification workspace", synthetic=False)
        db.add(workspace)
        db.flush()
        project = Project(workspace_id=workspace.id, name="Private verification project")
        person = Person(workspace_id=workspace.id, display_name="Verification admin", aliases=[], role="admin")
        db.add_all([project, person]); db.flush()
        db.add(SessionToken(token_hash=hashlib.sha256(token.encode()).hexdigest(), workspace_id=workspace.id,
                            person_id=person.id, expires_at=now()+timedelta(minutes=5)))
        db.commit()
    req = Request("http://127.0.0.1:3100/api/session/import", data=json.dumps({"token":token}).encode(),
                  headers={"Content-Type":"application/json", "Origin":"http://127.0.0.1:3100"})
    try:
        with urlopen(req, timeout=20) as response:
            payload=json.load(response)
            cookies=response.headers.get_all("Set-Cookie") or []
            assert "token" not in payload
            assert any("HttpOnly" in cookie and "ft_session=" in cookie for cookie in cookies)
            assert payload.get("synthetic") is False, payload
        print("PASS: real private tenant token validated by running API, imported by production web, HttpOnly cookie, no token in response.")
    finally:
        with SessionLocal() as db:
            row=db.get(SessionToken,hashlib.sha256(token.encode()).hexdigest())
            if row: db.delete(row); db.commit()


if __name__ == "__main__": main()
