"""Trello REST v1 adapter. No retries or persistence; worker owns operation leases."""
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
import re
import json
from urllib.parse import quote, urlsplit
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx


class ConnectorError(Exception):
    """Safe public error; never includes provider bodies, request URLs or tokens."""


class ReconciliationRequired(ConnectorError):
    pass


class RemoteConflict(ConnectorError):
    pass


class RateLimited(ConnectorError):
    def __init__(self, retry_after: int = 60):
        self.retry_after = retry_after
        super().__init__("TRELLO_RATE_LIMITED")


@dataclass(frozen=True)
class TrelloConfig:
    api_key: str = field(repr=False)
    token: str = field(repr=False)
    board_id: str
    list_id: str
    write_authorized: bool = False
    done_list_id: str | None = None
    due_complete_is_done: bool = False
    timezone: str = "Asia/Ho_Chi_Minh"


def _id(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-fA-F]{24}", value):
        raise ValueError("INVALID_TRELLO_ID")
    return value


def canonical_marker(canonical_id: str) -> str:
    return f"[FOLLOWTHROUGH:{UUID(str(canonical_id))}]"


class TrelloAdapter:
    def __init__(self, config: TrelloConfig, *, client: httpx.AsyncClient | None = None):
        _id(config.board_id)
        _id(config.list_id)
        if config.done_list_id:
            _id(config.done_list_id)
        if not config.api_key or not config.token:
            raise ValueError("TRELLO_SETUP_REQUIRED")
        ZoneInfo(config.timezone)
        self.config = config
        self._owned_client = client is None
        self._client = client or httpx.AsyncClient(timeout=10, follow_redirects=False, trust_env=False)

    async def aclose(self):
        if self._owned_client:
            await self._client.aclose()

    async def _request(self, method, path, *, params=None, payload=None):
        # OAuth header avoids putting credentials into URLs/access logs.
        auth = ('OAuth oauth_consumer_key="' + quote(self.config.api_key, safe="")
                + '", oauth_token="' + quote(self.config.token, safe="") + '"')
        try:
            async with self._client.stream(
                method, "https://api.trello.com/1" + path,
                params=params, json=payload, headers={"Authorization": auth},
                timeout=10, follow_redirects=False,
            ) as response:
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > 1024 * 1024:
                        if method != "GET":
                            raise ReconciliationRequired("TRELLO_WRITE_OUTCOME_UNKNOWN")
                        raise ConnectorError("TRELLO_RESPONSE_TOO_LARGE")
        except httpx.HTTPError:
            if method != "GET":
                raise ReconciliationRequired("TRELLO_WRITE_OUTCOME_UNKNOWN") from None
            raise ConnectorError("TRELLO_UNAVAILABLE") from None
        if response.status_code == 429:
            try:
                delay = max(1, int(response.headers.get("Retry-After", "60")))
            except ValueError:
                delay = 60
            raise RateLimited(delay)
        if response.status_code >= 500 and method != "GET":
            raise ReconciliationRequired("TRELLO_WRITE_OUTCOME_UNKNOWN")
        if not 200 <= response.status_code < 300:
            raise ConnectorError(f"TRELLO_HTTP_{response.status_code}")
        try:
            return json.loads(body)
        except ValueError:
            if method != "GET":
                raise ReconciliationRequired("TRELLO_WRITE_OUTCOME_UNKNOWN") from None
            raise ConnectorError("TRELLO_INVALID_RESPONSE") from None

    async def verify(self) -> dict:
        """Read-only handshake. Does NOT prove write permission."""
        member = await self._request("GET", "/members/me", params={"fields": "id"})
        target = await self._request("GET", f"/lists/{self.config.list_id}", params={"fields": "idBoard,closed"})
        if not isinstance(member, dict) or not member.get("id") or not isinstance(target, dict):
            raise ConnectorError("TRELLO_INVALID_RESPONSE")
        if target.get("idBoard") != self.config.board_id or target.get("closed") is not False:
            raise RemoteConflict("TRELLO_DESTINATION_MISMATCH")
        return {"status": "connected", "read_verified": True, "write_verified": False,
                "write_authorized": self.config.write_authorized, "member_id": member["id"]}

    def _result(self, card):
        if not isinstance(card, dict) or card.get("idBoard") != self.config.board_id:
            raise RemoteConflict("TRELLO_BOARD_MISMATCH")
        try:
            external_id = _id(card.get("id"))
            url = card["url"]
            parsed = urlsplit(url)
            if parsed.scheme != "https" or parsed.netloc != "trello.com" or not parsed.path.startswith("/c/"):
                raise ValueError()
        except (KeyError, TypeError, ValueError):
            raise ConnectorError("TRELLO_INVALID_RESPONSE") from None
        done = (self.config.done_list_id is not None and card.get("idList") == self.config.done_list_id)
        done |= self.config.due_complete_is_done and card.get("dueComplete") is True
        return {"external_id": external_id, "external_url": url,
                "remote_revision": card.get("dateLastActivity"),
                "status": "done" if done else "open", "archived": card.get("closed", False),
                "remote_description": card.get("desc"), "remote_title": card.get("name")}

    async def _card(self, card_id):
        card = await self._request("GET", f"/cards/{_id(card_id)}", params={
            "fields": "id,idBoard,idList,url,name,desc,due,dueComplete,idMembers,dateLastActivity,closed"})
        self._result(card)
        return card

    async def read(self, card_id) -> dict:
        return self._result(await self._card(card_id))

    get = read

    async def reconcile(self, canonical_id) -> dict | None:
        marker = canonical_marker(canonical_id)
        # All cards includes archived cards: never recreate an archived mapping silently.
        cards = await self._request("GET", f"/boards/{self.config.board_id}/cards/all", params={
            "fields": "id,idBoard,idList,url,name,desc,dueComplete,dateLastActivity,closed"})
        if not isinstance(cards, list):
            raise ConnectorError("TRELLO_INVALID_RESPONSE")
        matches = [card for card in cards if isinstance(card, dict)
                   and marker in str(card.get("desc", "")).splitlines()]
        if len(matches) > 1:
            raise ReconciliationRequired("TRELLO_DUPLICATE_CANONICAL_MARKER")
        return self._result(matches[0]) if matches else None

    def _payload(self, task):
        marker = canonical_marker(task["id"])
        title = task.get("title")
        description = task.get("description", "")
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 1000:
            raise ValueError("INVALID_TASK_TITLE")
        if not isinstance(description, str) or len(description) > 12000 or "[FOLLOWTHROUGH:" in description:
            raise ValueError("INVALID_TASK_DESCRIPTION")
        payload = {"name": title, "desc": description + "\n\n" + marker}
        if "due_at" in task or "due_date" in task:
            due = task.get("due_at")
            if due:
                parsed = datetime.fromisoformat(due.replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    raise ValueError("DUE_TIMEZONE_REQUIRED")
                payload["due"] = parsed.astimezone(timezone.utc).isoformat()
            elif task.get("due_date"):
                # Date-only destination policy: local 23:59; canonical task remains date-only.
                day = date.fromisoformat(task["due_date"])
                payload["due"] = datetime.combine(day, time(23, 59), ZoneInfo(self.config.timezone)).astimezone(timezone.utc).isoformat()
            else:
                payload["due"] = None
        if "member_ids" in task:
            members = task["member_ids"]
            if not isinstance(members, list) or len(members) > 50:
                raise ValueError("INVALID_MEMBER_MAPPING")
            payload["idMembers"] = [_id(member) for member in members]
        # No status/archive/list writes: completion is a configured pull signal only.
        return payload

    def _authorize(self, operation_key):
        if not self.config.write_authorized:
            raise ConnectorError("TRELLO_WRITE_NOT_AUTHORIZED")
        if not isinstance(operation_key, str) or not 1 <= len(operation_key) <= 256:
            raise ValueError("INVALID_OPERATION_KEY")

    async def create(self, task: dict, operation_key: str) -> dict:
        self._authorize(operation_key)
        payload = self._payload(task)
        existing = await self.reconcile(task["id"])
        if existing:
            return existing
        payload["idList"] = self.config.list_id
        card = await self._request("POST", "/cards", payload=payload)
        try:
            if canonical_marker(task["id"]) not in card.get("desc", "").splitlines():
                raise ValueError()
            return self._result(card)
        except (ValueError, AttributeError, ConnectorError):
            raise ReconciliationRequired("TRELLO_CREATE_RESPONSE_UNCONFIRMED") from None

    async def update(self, card_id, task: dict, operation_key: str) -> dict:
        self._authorize(operation_key)
        payload = self._payload(task)
        card = await self._card(card_id)
        if canonical_marker(task["id"]) not in card.get("desc", "").splitlines():
            raise RemoteConflict("TRELLO_CANONICAL_MARKER_MISMATCH")
        expected = task.get("expected_remote_revision")
        if not expected or card.get("dateLastActivity") != expected or card.get("closed"):
            raise RemoteConflict("TRELLO_REMOTE_CHANGED")
        # Description updates require persisted last-synced description; preserve human notes.
        expected_description = task.get("expected_remote_description", payload["desc"])
        if card.get("desc") != expected_description:
            raise RemoteConflict("TRELLO_DESCRIPTION_CONFLICT")
        updated = await self._request("PUT", f"/cards/{_id(card_id)}", payload=payload)
        return self._result(updated)
