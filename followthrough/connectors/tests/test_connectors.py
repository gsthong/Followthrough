"""Offline HTTP contract tests ONLY. No real Slack/Trello account/API writes."""
import asyncio
from dataclasses import replace
import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import httpx
from fastapi import FastAPI
import pytest

from followthrough_connectors.slack import make_slack_router, proposal_blocks, SlackClient, verify_signature
from followthrough_connectors.trello import (
    TrelloAdapter, TrelloConfig, ConnectorError, RateLimited, ReconciliationRequired,
    RemoteConflict, canonical_marker,
)

SECRET = "synthetic-signing-secret"
TASK_ID = "11111111-1111-4111-8111-111111111111"
BOARD, LIST, CARD, MEMBER = "a" * 24, "b" * 24, "c" * 24, "d" * 24
CONFIG = TrelloConfig("synthetic-key", "synthetic-token", BOARD, LIST, write_authorized=True)
TASK = {"id": TASK_ID, "title": "API docs", "description": "Approved synthetic content", "due_date": "2026-11-29"}


def run(coro):
    return asyncio.run(coro)


def signed(body, timestamp=None):
    ts = str(int(time.time()) if timestamp is None else timestamp)
    return {"x-slack-request-timestamp": ts, "x-slack-signature": "v0=" + hmac.new(
        SECRET.encode(), b"v0:" + ts.encode() + b":" + body, hashlib.sha256).hexdigest()}


class Bridge:
    def __init__(self):
        self.enabled = True
        self.admin = True
        self.jobs = {}
        self.commands = []
        self.actions = []
        self.fail = False
        self.slow = False

    async def slack_context(self, team_id, channel_id, user_id):
        if team_id != "T1" or user_id not in {"U1", "UBOT"} or channel_id != "C1":
            return None
        return {"workspace_id": "w1", "project_id": "p1", "person_id": "p2",
                "is_admin": self.admin, "enabled": self.enabled, "bot_user_id": "UBOT"}

    async def enqueue_slack(self, **kwargs):
        if self.fail:
            raise RuntimeError("synthetic DB failure")
        if self.slow:
            await asyncio.sleep(10)
        self.jobs.setdefault(kwargs["event_id"], kwargs)
        return {"job_id": kwargs["event_id"]}

    async def slack_command(self, context, command, text):
        self.commands.append((context, command, text))
        return {"text": "Synthetic bridge result", "blocks": []}

    async def slack_action(self, context, action_id, value):
        self.actions.append((context, action_id, value))
        return {"text": "Synthetic bridge action"}


def event(**changes):
    message = {"type": "message", "channel": "C1", "user": "U1", "text": "Tôi làm docs", "ts": "1795650000.000001"}
    message.update(changes)
    return {"type": "event_callback", "team_id": "T1", "event_id": "Ev1", "event": message}


async def slack_post(bridge, payload, path="events", *, body=None, headers=None, transport=None):
    app = FastAPI()
    app.include_router(make_slack_router(bridge, signing_secret=SECRET, bot_token="synthetic-bot-token", client=transport))
    data = json.dumps(payload, ensure_ascii=False).encode() if body is None else body
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test") as client:
        return await client.post("/webhooks/slack/" + path, content=data, headers=signed(data) if headers is None else headers)


def card(**changes):
    value = {"id": CARD, "idBoard": BOARD, "idList": LIST, "url": "https://trello.com/c/synthetic",
             "name": TASK["title"], "desc": TASK["description"] + "\n\n" + canonical_marker(TASK_ID),
             "dateLastActivity": "2026-11-26T06:00:00Z", "closed": False, "dueComplete": False}
    value.update(changes)
    return value


def adapter(handler, config=CONFIG):
    return TrelloAdapter(config, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


def test_signature_raw_body_timestamp_and_mutation():
    body = b"text=a%2Bb&user=U1"
    headers = signed(body)
    assert verify_signature(SECRET, body, headers["x-slack-request-timestamp"], headers["x-slack-signature"])
    assert not verify_signature(SECRET, body + b" ", headers["x-slack-request-timestamp"], headers["x-slack-signature"])
    for ts in [int(time.time()) - 301, int(time.time()) + 301, "invalid"]:
        h = signed(body, ts)
        assert not verify_signature(SECRET, body, h["x-slack-request-timestamp"], h["x-slack-signature"])


def test_slack_challenge_and_unsigned_rejected():
    bridge = Bridge()
    result = run(slack_post(bridge, {"type": "url_verification", "challenge": "verify-me"}))
    assert result.json() == {"challenge": "verify-me"}
    assert run(slack_post(bridge, event(), headers={})).status_code == 401
    assert not bridge.jobs


def test_slack_retry_thread_and_durable_ack():
    bridge = Bridge()
    payload = event(thread_ts="1795649000.000001")
    async def check():
        result = await slack_post(bridge, payload)
        assert result.status_code == 200 and len(bridge.jobs) == 1
        raw = json.dumps(payload).encode()
        headers = {**signed(raw), "x-slack-retry-num": "1", "x-slack-retry-reason": "http_timeout"}
        assert (await slack_post(bridge, payload, body=raw, headers=headers)).status_code == 200
    run(check())
    assert len(bridge.jobs) == 1  # fake bridge models required durable unique event constraint
    job = bridge.jobs["Ev1"]
    assert job["thread_id"] == "1795649000.000001"
    assert job["source_object_id"] == "C1:1795650000.000001"
    assert job["metadata"]["source_actor_id"] == "U1"


def test_slack_edit_nested_message_and_delete_tombstone():
    bridge = Bridge()
    payload = event(subtype="message_changed", message={"user": "U1", "text": "Sửa docs", "ts": "1795650000.000001",
        "thread_ts": "1795649000.000001", "edited": {"user": "U1", "ts": "1795651000.000001"}})
    assert run(slack_post(bridge, payload)).status_code == 200
    job = bridge.jobs["Ev1"]
    assert job["revision"] == "1795651000.000001" and job["text"] == "Sửa docs"
    payload = event(subtype="message_deleted", deleted_ts="1795650000.000001", previous_message={"user": "U1"})
    payload["event_id"] = "Ev2"
    assert run(slack_post(bridge, payload)).status_code == 200
    assert bridge.jobs["Ev2"]["metadata"]["source_removed"] is True
    assert bridge.jobs["Ev2"]["text"] == ""


@pytest.mark.parametrize("changes", [{"bot_id": "B1"}, {"user": "UBOT"}, {"subtype": "channel_join"}])
def test_slack_bot_and_irrelevant_subtype_guard(changes):
    bridge = Bridge()
    assert run(slack_post(bridge, event(**changes))).status_code == 200
    assert not bridge.jobs


def test_slack_disabled_unmapped_guard_and_body_limit():
    bridge = Bridge()
    bridge.enabled = False
    assert run(slack_post(bridge, event())).status_code == 200
    bridge.enabled = True
    assert run(slack_post(bridge, event(user="UNMAPPED"))).status_code == 200
    assert not bridge.jobs
    assert run(slack_post(bridge, {}, body=b"x" * (128 * 1024 + 1))).status_code == 413
    assert run(slack_post(bridge, {}, body=b"{bad-json")).status_code == 400


def test_slack_enqueue_failure_not_success():
    bridge = Bridge()
    bridge.fail = True
    assert run(slack_post(bridge, event())).status_code == 500
    assert not bridge.jobs


def test_slack_ack_deadline():
    bridge = Bridge()
    bridge.slow = True
    start = time.monotonic()
    response = run(slack_post(bridge, event()))
    assert response.status_code == 503
    assert time.monotonic() - start < 3
    assert not bridge.jobs


def test_commands_and_admin_guard():
    bridge = Bridge()
    fields = {"team_id": "T1", "channel_id": "C1", "user_id": "U1", "command": "/followthrough", "text": "mine"}
    response = run(slack_post(bridge, {}, "commands", body=urlencode(fields).encode()))
    assert response.status_code == 200 and response.json()["response_type"] == "ephemeral"
    assert bridge.commands[0][1:] == ("mine", "")
    bridge.admin = False
    fields["text"] = "pause"
    assert run(slack_post(bridge, {}, "commands", body=urlencode(fields).encode())).status_code == 403


def test_message_shortcut_confirmation_modal_then_durable_enqueue():
    bridge = Bridge()
    sent = []
    def handler(request):
        assert request.url.host == "slack.com" and request.url.path == "/api/views.open"
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"ok": True})
    payload = {"type": "message_action", "callback_id": "followthrough_capture", "team": {"id": "T1"},
               "user": {"id": "U1"}, "channel": {"id": "C1"}, "trigger_id": "synthetic-trigger",
               "message": event()["event"]}
    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as transport:
            result = await slack_post(bridge, {}, "interactions", body=urlencode({"payload": json.dumps(payload)}).encode(), transport=transport)
            assert result.status_code == 200 and not bridge.jobs
        view = sent[0]["view"]
        assert view["type"] == "modal" and view["submit"]["text"] == "Phân tích"
        confirmation = {"type": "view_submission", "team": {"id": "T1"}, "user": {"id": "U1"}, "view": view}
        result = await slack_post(bridge, {}, "interactions", body=urlencode({"payload": json.dumps(confirmation)}).encode())
        assert result.status_code == 200 and len(bridge.jobs) == 1
    run(check())


def test_block_actions_bridge_and_unmapped_guard():
    bridge = Bridge()
    blocks = proposal_blocks("proposal-1", "Duyệt công việc", 2)
    action = blocks["blocks"][1]["elements"][0]
    payload = {"type": "block_actions", "team": {"id": "T1"}, "user": {"id": "U1"}, "channel": {"id": "C1"}, "actions": [action]}
    response = run(slack_post(bridge, {}, "interactions", body=urlencode({"payload": json.dumps(payload)}).encode()))
    assert response.status_code == 200 and bridge.actions[0][1] == "followthrough_accept"
    payload["user"]["id"] = "UNMAPPED"
    assert run(slack_post(bridge, {}, "interactions", body=urlencode({"payload": json.dumps(payload)}).encode())).status_code == 403


def test_trello_create_update_read_auth_and_date_policy():
    requests = []
    def handler(request):
        requests.append(request)
        assert "synthetic-token" not in str(request.url)
        assert request.headers["Authorization"] == 'OAuth oauth_consumer_key="synthetic-key", oauth_token="synthetic-token"'
        if request.url.path.endswith("/cards/all"):
            return httpx.Response(200, json=[])
        if request.method == "GET":
            return httpx.Response(200, json=card())
        body = json.loads(request.content)
        assert body["desc"].splitlines()[-1] == canonical_marker(TASK_ID)
        assert body["due"] == "2026-11-29T16:59:00+00:00"
        return httpx.Response(200, json=card(**body))
    async def check():
        api = adapter(handler)
        created = await api.create(TASK, "t:1:create")
        assert created["external_id"] == CARD
        assert created["remote_description"] == card()["desc"]
        assert created["remote_title"] == TASK["title"]
        updated = await api.update(CARD, {**TASK, "expected_remote_revision": "2026-11-26T06:00:00Z"}, "t:2:update")
        assert updated["external_id"] == CARD
        assert (await api.read(CARD))["status"] == "open"
        await api._client.aclose()
    run(check())
    assert [r.method for r in requests] == ["GET", "POST", "GET", "PUT", "GET"]


def test_trello_retry_reconciles_stable_task_not_operation_marker():
    methods = []
    def handler(request):
        methods.append(request.method)
        return httpx.Response(200, json=[card()])
    api = adapter(handler)
    assert run(api.create(TASK, "different-operation-key"))["external_id"] == CARD
    assert methods == ["GET"]
    assert canonical_marker(TASK_ID) != canonical_marker("22222222-2222-4222-8222-222222222222")


def test_trello_timeout_unknown_create_no_blind_retry():
    methods = []
    def handler(request):
        methods.append(request.method)
        if request.method == "GET":
            return httpx.Response(200, json=[])
        raise httpx.ReadTimeout("synthetic token in upstream exception", request=request)
    api = adapter(handler)
    with pytest.raises(ReconciliationRequired, match="TRELLO_WRITE_OUTCOME_UNKNOWN") as caught:
        run(api.create(TASK, "op"))
    assert methods == ["GET", "POST"]
    assert "synthetic-token" not in str(caught.value) and caught.value.__cause__ is None


@pytest.mark.parametrize("status,exception", [(429, RateLimited), (503, ReconciliationRequired), (401, ConnectorError)])
def test_trello_errors_no_credentials_or_upstream_body(status, exception):
    methods = []
    def handler(request):
        methods.append(request.method)
        if request.method == "GET":
            return httpx.Response(200, json=[])
        return httpx.Response(status, text="synthetic-token private data", headers={"Retry-After": "42"})
    with pytest.raises(exception) as caught:
        run(adapter(handler).create(TASK, "op"))
    assert "synthetic-token" not in str(caught.value)
    if status == 429:
        assert caught.value.retry_after == 42
    assert methods == ["GET", "POST"]


def test_trello_duplicate_marker_and_exact_line_matching():
    with pytest.raises(ReconciliationRequired, match="DUPLICATE"):
        run(adapter(lambda r: httpx.Response(200, json=[card(), card()])).reconcile(TASK_ID))
    assert run(adapter(lambda r: httpx.Response(200, json=[card(desc="prefix" + canonical_marker(TASK_ID))])).reconcile(TASK_ID)) is None


@pytest.mark.parametrize("changed", [{"dateLastActivity": "newer"}, {"desc": "human edited"}, {"idBoard": "e" * 24}, {"closed": True}])
def test_trello_remote_conflict_never_put(changed):
    methods = []
    def handler(request):
        methods.append(request.method)
        return httpx.Response(200, json=card(**changed))
    with pytest.raises(RemoteConflict):
        run(adapter(handler).update(CARD, {**TASK, "expected_remote_revision": "2026-11-26T06:00:00Z"}, "op"))
    assert methods == ["GET"]


def test_trello_read_completion_explicit_mapping_only():
    handler = lambda r: httpx.Response(200, json=card(dueComplete=True))
    assert run(adapter(handler).read(CARD))["status"] == "open"
    assert run(adapter(handler, replace(CONFIG, due_complete_is_done=True)).read(CARD))["status"] == "done"


def test_trello_verify_read_only_and_write_optin():
    methods = []
    def handler(request):
        methods.append(request.method)
        return httpx.Response(200, json={"id": MEMBER} if request.url.path.endswith("/me") else {"idBoard": BOARD, "closed": False})
    api = adapter(handler, replace(CONFIG, write_authorized=False))
    assert run(api.verify())["write_verified"] is False
    with pytest.raises(ConnectorError, match="WRITE_NOT_AUTHORIZED"):
        run(api.create(TASK, "op"))
    assert methods == ["GET", "GET"]
    assert "synthetic-token" not in repr(CONFIG) and "synthetic-key" not in repr(CONFIG)


def test_trello_response_cap_fail_closed():
    with pytest.raises(ConnectorError, match="RESPONSE_TOO_LARGE"):
        run(adapter(lambda r: httpx.Response(200, content=b"x" * (1024 * 1024 + 1))).reconcile(TASK_ID))


def test_duplicate_message_and_mention_share_revision():
    bridge = Bridge()
    first = event(event_ts="1795650001.000001")
    second = event(type="app_mention", event_ts="1795650002.000001")
    second["event_id"] = "Ev2"
    assert run(slack_post(bridge, first)).status_code == 200
    assert run(slack_post(bridge, second)).status_code == 200
    assert bridge.jobs["Ev1"]["revision"] == bridge.jobs["Ev2"]["revision"]


def test_slack_api_rate_limit_and_no_response_url_fetch():
    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(429, headers={"Retry-After": "27"}))) as client:
            api = SlackClient("synthetic-token", client=client)
            with pytest.raises(RateLimited) as caught:
                await api.call("chat.update", {"channel": "C1", "ts": "1", "text": "update"})
            assert caught.value.retry_after == 27
            with pytest.raises(ValueError):
                await api.call("https://untrusted.invalid", {})
    run(check())
