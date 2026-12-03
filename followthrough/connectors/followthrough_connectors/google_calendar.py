"""Fixed-origin Google Calendar v3 OAuth transport; no OAuth credential storage.

Official events insert/update contract: https://developers.google.com/workspace/calendar/api/v3/reference/events
Caller owns authorization, token refresh, durable outbox and per-task serialization.
"""

from datetime import date, timedelta
import json
from urllib.parse import quote
from uuid import UUID

import httpx


class CalendarError(Exception):
    pass


class CalendarConflict(CalendarError):
    pass


class CalendarWriteUncertain(CalendarError):
    pass


class CalendarRateLimited(CalendarError):
    def __init__(self, retry_after=60):
        self.retry_after = retry_after
        super().__init__("CALENDAR_RATE_LIMITED")


def event_id(task_id):
    # Google event IDs use base32hex (a-v,0-9); UUID hex is a valid subset.
    return "ft" + UUID(str(task_id)).hex


class GoogleCalendarClient:
    def __init__(self, access_token, calendar_id, *, client=None):
        if not isinstance(access_token, str) or not access_token or any(c.isspace() for c in access_token):
            raise ValueError("CALENDAR_SETUP_REQUIRED")
        if not isinstance(calendar_id, str) or not 1 <= len(calendar_id) <= 512 or any(ord(c) < 32 for c in calendar_id):
            raise ValueError("CALENDAR_INVALID_ID")
        self._token = access_token
        self.calendar_id = calendar_id
        self._base = "https://www.googleapis.com/calendar/v3/calendars/" + quote(calendar_id, safe="")
        self._owned = client is None
        self._client = client or httpx.AsyncClient(trust_env=False, follow_redirects=False)

    async def aclose(self):
        if self._owned:
            await self._client.aclose()

    async def _request(self, method, suffix="", *, payload=None, etag=None, missing=False, collision=False):
        headers = {"Authorization": "Bearer " + self._token}
        if etag:
            headers["If-Match"] = etag
        try:
            async with self._client.stream(method, self._base + suffix, json=payload,
                    params={"sendUpdates": "none"} if method != "GET" else None,
                    headers=headers, timeout=10, follow_redirects=False) as response:
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > 1024 * 1024:
                        if method != "GET":
                            raise CalendarWriteUncertain("CALENDAR_WRITE_OUTCOME_UNKNOWN")
                        raise CalendarError("CALENDAR_RESPONSE_TOO_LARGE")
            if response.status_code == 404 and missing:
                return None
            if response.status_code == 409 and collision:
                return {"_collision": True}
            if response.status_code == 412:
                raise CalendarConflict("CALENDAR_REMOTE_CHANGED")
            if response.status_code == 429:
                try:
                    delay = max(1, int(response.headers.get("Retry-After", "60")))
                except ValueError:
                    delay = 60
                raise CalendarRateLimited(delay)
            if response.status_code >= 500 and method != "GET":
                raise CalendarWriteUncertain("CALENDAR_WRITE_OUTCOME_UNKNOWN")
            if not 200 <= response.status_code < 300:
                raise CalendarError(f"CALENDAR_HTTP_{response.status_code}")
            try:
                data = json.loads(body)
                if not isinstance(data, dict):
                    raise ValueError()
                return data
            except ValueError:
                if method != "GET":
                    raise CalendarWriteUncertain("CALENDAR_WRITE_OUTCOME_UNKNOWN") from None
                raise CalendarError("CALENDAR_INVALID_RESPONSE") from None
        except httpx.HTTPError:
            if method != "GET":
                raise CalendarWriteUncertain("CALENDAR_WRITE_OUTCOME_UNKNOWN") from None
            raise CalendarError("CALENDAR_UNAVAILABLE") from None

    async def verify(self):
        calendar = await self._request("GET")
        if not isinstance(calendar.get("id"), str):
            raise CalendarError("CALENDAR_INVALID_RESPONSE")
        if self.calendar_id != "primary" and calendar["id"] != self.calendar_id:
            raise CalendarConflict("CALENDAR_ID_MISMATCH")
        return {"calendar_id": calendar["id"], "read_verified": True, "write_verified": False}

    def _result(self, remote, task_id):
        canonical = str(UUID(str(task_id)))
        marker = (remote.get("extendedProperties") or {}).get("private") or {}
        if remote.get("id") != event_id(task_id) or marker.get("followthrough_task_id") != canonical:
            raise CalendarConflict("CALENDAR_CANONICAL_MARKER_MISMATCH")
        return {"external_id": remote["id"], "external_url": remote.get("htmlLink"),
                "remote_revision": remote.get("etag"), "status": remote.get("status"),
                "remote_summary": remote.get("summary"), "remote_description": remote.get("description")}

    async def read(self, task_id):
        remote = await self._request("GET", "/events/" + event_id(task_id), missing=True)
        return self._result(remote, task_id) if remote is not None else None

    def _payload(self, task):
        canonical = str(UUID(str(task["id"])))
        title = task.get("title")
        if not isinstance(title, str) or not 1 <= len(title) <= 1000:
            raise ValueError("CALENDAR_INVALID_TITLE")
        day = date.fromisoformat(task["due_date"])
        status = task.get("status", "open")
        if status not in {"open", "in_progress", "blocked", "done", "cancelled"}:
            raise ValueError("CALENDAR_INVALID_STATUS")
        evidence = task.get("evidence_ids", [])
        if not isinstance(evidence, list) or len(evidence) > 100:
            raise ValueError("CALENDAR_INVALID_EVIDENCE")
        evidence = [str(UUID(str(value))) for value in evidence]
        # Deliberately excludes task.description/raw quotes: source IDs are sufficient.
        return {"id": event_id(canonical), "summary": ("[Done] " if status == "done" else "") + title,
                "description": "FOLLOWTHROUGH task: " + canonical + "\nStatus: " + status
                    + "\nEvidence IDs: " + ", ".join(evidence),
                "start": {"date": day.isoformat()}, "end": {"date": (day + timedelta(days=1)).isoformat()},
                "status": "cancelled" if status == "cancelled" else "confirmed",
                "extendedProperties": {"private": {"followthrough_task_id": canonical}},
                "reminders": {"useDefault": False, "overrides": []}}

    async def upsert(self, task, operation_key=None):
        payload = self._payload(task)
        suffix = "/events/" + payload["id"]
        previous = await self._request("GET", suffix, missing=True)
        if previous is None:
            result = await self._request("POST", "/events", payload=payload, collision=True)
            if result.get("_collision"):
                # Deterministic ID collision proves no need for a second create.
                result = await self._request("GET", suffix)
                self._result(result, task["id"])
                raise CalendarConflict("CALENDAR_CREATE_EXISTS_REVIEW_REQUIRED")
        else:
            self._result(previous, task["id"])
            etag = previous.get("etag")
            if not isinstance(etag, str) or not etag:
                raise CalendarConflict("CALENDAR_ETAG_REQUIRED")
            expected = task.get("expected_remote_revision")
            if expected is not None and expected != etag:
                raise CalendarConflict("CALENDAR_REMOTE_CHANGED")
            # Never drop user-added attendees/recurrence or overwrite unrelated human edits.
            if any(previous.get(field) for field in (
                "attendees", "recurrence", "location", "attachments", "conferenceData",
            )):
                raise CalendarConflict("CALENDAR_UNMANAGED_FIELDS_REVIEW_REQUIRED")
            if expected is None:
                if any(previous.get(key) != payload.get(key) for key in ("summary", "description", "start", "end", "status")):
                    raise CalendarConflict("CALENDAR_BASELINE_REQUIRED")
                return self._result(previous, task["id"])
            result = await self._request("PUT", suffix, payload=payload, etag=etag)
        try:
            return self._result(result, task["id"])
        except (CalendarError, AttributeError, TypeError):
            raise CalendarWriteUncertain("CALENDAR_WRITE_RESPONSE_UNCONFIRMED") from None
