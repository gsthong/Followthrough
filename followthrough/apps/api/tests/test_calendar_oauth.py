import hashlib
import json

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth import create_demo
from app.calendar_routes import Start, callback, secret_path, start, sync_status
from app.db import Base, IntegrationConnection, Person, Workspace


def test_oauth_scoped_state_tokens_private_and_per_provider_status(monkeypatch, tmp_path):
    for key, value in {
        "GOOGLE_CLIENT_ID": "synthetic-client",
        "GOOGLE_CLIENT_SECRET": "synthetic-secret",
        "GOOGLE_REDIRECT_URI": "http://127.0.0.1:3100/calendar-callback",
        "GOOGLE_CALENDAR_ID": "test@group.calendar.google.com",
        "GOOGLE_TOKEN_DIRECTORY": str(tmp_path),
    }.items():
        monkeypatch.setenv(key, value)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(engine, expire_on_commit=False)() as db:
        s = create_demo(db)
        context = {
            "workspace": db.get(Workspace, s["workspace"]["id"]),
            "person": db.get(Person, s["person"]["id"]),
        }
        body = Start(project_id=s["project"]["id"], consent_to_process=True)
        with pytest.raises(HTTPException) as denied:
            start(body, context, db)
        assert denied.value.status_code == 403
        context["workspace"].synthetic = False
        db.commit()
        answer = start(body, context, db)
        assert answer["authorization_url"].startswith("https://accounts.google.com/")
        from urllib.parse import parse_qs, urlsplit

        state = parse_qs(urlsplit(answer["authorization_url"]).query)["state"][0]
        c = db.scalar(
            select(IntegrationConnection).where(IntegrationConnection.provider == "google_calendar")
        )
        assert c.config["state_hash"] == hashlib.sha256(
            state.encode()
        ).hexdigest() and "refresh_token" not in json.dumps(c.config)
        path = secret_path(context["workspace"].id)
        assert path.stat().st_mode & 0o777 == 0o600
        import asyncio

        with pytest.raises(HTTPException) as denied:
            asyncio.run(callback("wrong", "synthetic", "", context, db))
        assert denied.value.status_code == 403
        status = sync_status(s["project"]["id"], context, db)
        assert len(status["providers"]) == 2
        assert all(not x["write_authorized"] for x in status["providers"])
    engine.dispose()
