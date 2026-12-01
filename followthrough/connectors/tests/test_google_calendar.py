"""Offline Google Calendar contract tests. No OAuth or live Google calls."""
import asyncio
import json

import httpx
import pytest

from followthrough_connectors.google_calendar import (
    GoogleCalendarClient, CalendarError, CalendarConflict, CalendarRateLimited,
    CalendarWriteUncertain, event_id,
)

ID = "11111111-1111-4111-8111-111111111111"
TASK = {"id": ID, "title": "API docs", "due_date": "2026-12-31", "status": "open",
        "description": "RAW PRIVATE QUOTE NEVER SENT", "evidence_ids": []}
TOKEN = "synthetic-token"


def remote(**changes):
    data = {"id": event_id(ID), "etag": '"revision1"', "status": "confirmed",
            "extendedProperties": {"private": {"followthrough_task_id": ID}}}
    data.update(changes)
    return data


async def exercise(handler, operation):
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = GoogleCalendarClient(TOKEN, "sandbox@example.invalid", client=http)
        result = await operation(client)
        await client.aclose()
        assert not http.is_closed
        return result


def test_verify_read_only_fixed_host_and_bearer():
    calls = []
    def handler(req):
        calls.append(req)
        assert req.url.host == "www.googleapis.com" and req.headers["Authorization"] == "Bearer " + TOKEN
        assert TOKEN not in str(req.url)
        return httpx.Response(200, json={"id": "sandbox@example.invalid"})
    assert asyncio.run(exercise(handler, lambda c: c.verify()))["write_verified"] is False
    assert len(calls) == 1 and calls[0].method == "GET"


def test_create_deterministic_all_day_and_no_private_quote_or_invites():
    calls = []
    def handler(req):
        calls.append(req)
        if req.method == "GET":
            return httpx.Response(404)
        data = json.loads(req.content)
        assert data["id"] == event_id(ID) and set(data["id"]) <= set("0123456789abcdefghijklmnopqrstuv")
        assert data["start"] == {"date": "2026-12-31"} and data["end"] == {"date": "2027-01-01"}
        assert "RAW PRIVATE" not in str(data) and "attendees" not in data
        assert data["reminders"] == {"useDefault": False, "overrides": []}
        assert req.url.params["sendUpdates"] == "none"
        return httpx.Response(200, json=remote(**data))
    assert asyncio.run(exercise(handler, lambda c: c.upsert(TASK)))["external_id"] == event_id(ID)
    assert [r.method for r in calls] == ["GET", "POST"]


def test_update_if_match_with_persisted_revision():
    calls = []
    def handler(req):
        calls.append(req)
        if req.method == "GET":
            return httpx.Response(200, json=remote())
        assert req.method == "PUT" and req.headers["If-Match"] == '"revision1"'
        return httpx.Response(200, json=remote(**json.loads(req.content)))
    asyncio.run(exercise(handler, lambda c: c.upsert({**TASK, "expected_remote_revision": '"revision1"'})))
    assert len(calls) == 2


def test_412_is_conflict_not_retry():
    methods = []
    def handler(req):
        methods.append(req.method)
        return httpx.Response(200, json=remote()) if req.method == "GET" else httpx.Response(412)
    with pytest.raises(CalendarConflict, match="REMOTE_CHANGED"):
        asyncio.run(exercise(handler, lambda c: c.upsert({**TASK, "expected_remote_revision": '"revision1"'})))
    assert methods == ["GET", "PUT"]


def test_409_reconciles_same_id_without_second_post():
    methods = []
    def handler(req):
        methods.append(req.method)
        if len(methods) == 1:
            return httpx.Response(404)
        if req.method == "POST":
            return httpx.Response(409)
        return httpx.Response(200, json=remote())
    with pytest.raises(CalendarConflict, match="CREATE_EXISTS_REVIEW"):
        asyncio.run(exercise(handler, lambda c: c.upsert(TASK)))
    assert methods == ["GET", "POST", "GET"]


def test_timeout_write_uncertain_no_blind_retry():
    methods = []
    def handler(req):
        methods.append(req.method)
        if req.method == "GET":
            return httpx.Response(404)
        raise httpx.ReadTimeout(TOKEN, request=req)
    with pytest.raises(CalendarWriteUncertain) as caught:
        asyncio.run(exercise(handler, lambda c: c.upsert(TASK)))
    assert methods == ["GET", "POST"] and TOKEN not in str(caught.value)


def test_rate_limit_safe_and_response_bound():
    with pytest.raises(CalendarRateLimited) as caught:
        asyncio.run(exercise(lambda r: httpx.Response(429, headers={"Retry-After": "19"}), lambda c: c.verify()))
    assert caught.value.retry_after == 19
    with pytest.raises(CalendarError, match="RESPONSE_TOO_LARGE"):
        asyncio.run(exercise(lambda r: httpx.Response(200, content=b"x" * (1024 * 1024 + 1)), lambda c: c.verify()))


def test_marker_mismatch_never_overwrites_foreign_event():
    methods = []
    def handler(req):
        methods.append(req.method)
        return httpx.Response(200, json=remote(extendedProperties={}))
    with pytest.raises(CalendarConflict, match="MARKER_MISMATCH"):
        asyncio.run(exercise(handler, lambda c: c.upsert(TASK)))
    assert methods == ["GET"]


def test_done_cancelled_and_missing_due_validation():
    async def check(client):
        assert client._payload({**TASK, "status": "done"})["summary"].startswith("[Done]")
        assert client._payload({**TASK, "status": "cancelled"})["status"] == "cancelled"
        with pytest.raises((KeyError, ValueError, TypeError)):
            await client.upsert({**TASK, "due_date": None})
    asyncio.run(exercise(lambda r: pytest.fail("validation must precede transport"), check))


def test_remote_attendees_preserved_by_refusing_overwrite():
    with pytest.raises(CalendarConflict, match="UNMANAGED_FIELDS"):
        asyncio.run(exercise(lambda r: httpx.Response(200, json=remote(attendees=[{"email": "human@example.invalid"}])),
            lambda c: c.upsert({**TASK, "expected_remote_revision": '"revision1"'})))
