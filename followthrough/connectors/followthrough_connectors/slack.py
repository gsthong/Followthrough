"""Slack signed HTTP receiver. Bridge must commit durable jobs before returning."""
import asyncio
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
import time
from urllib.parse import parse_qs

import httpx
from fastapi import APIRouter, HTTPException, Request

from .trello import ConnectorError, RateLimited


MAX_BODY = 128 * 1024


def verify_signature(secret, body, timestamp, signature, *, now=None):
    try:
        if not secret or abs((time.time() if now is None else now) - int(timestamp)) > 300:
            return False
        expected = "v0=" + hmac.new(secret.encode(), b"v0:" + timestamp.encode() + b":" + body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature)
    except (TypeError, ValueError, AttributeError):
        return False


def message_blocks(text: str) -> dict:
    return {"response_type": "ephemeral", "text": text, "blocks": [
        {"type": "section", "text": {"type": "plain_text", "text": text[:3000]}}]}


def proposal_blocks(proposal_id: str, title: str, expected_version: int | None = None) -> dict:
    value = json.dumps({"proposal_id": proposal_id, "expected_version": expected_version}, separators=(",", ":"))
    if len(value) > 2000:
        raise ValueError("PROPOSAL_ID_TOO_LONG")
    return {"text": title[:3000], "blocks": [
        {"type": "section", "text": {"type": "plain_text", "text": title[:3000]}},
        {"type": "actions", "elements": [
            {"type": "button", "text": {"type": "plain_text", "text": label},
             "action_id": action, "value": value}
            for action, label in [("followthrough_accept", "Chấp nhận"),
                                  ("followthrough_edit", "Sửa"), ("followthrough_reject", "Từ chối")]]}]}


class SlackClient:
    """Small allowlisted Web API client. No response_url requests or history polling."""
    def __init__(self, token, *, client=None):
        self._token = token
        self._client = client

    async def call(self, method, payload):
        if method not in {"views.open", "chat.postMessage", "chat.update", "chat.getPermalink", "auth.test"}:
            raise ValueError("UNSUPPORTED_SLACK_METHOD")
        if not self._token:
            raise ConnectorError("SLACK_SETUP_REQUIRED")
        async def send(client):
            try:
                if method == "chat.getPermalink":
                    response = await client.get("https://slack.com/api/" + method, params=payload,
                        headers={"Authorization": "Bearer " + self._token}, timeout=8, follow_redirects=False)
                else:
                    response = await client.post("https://slack.com/api/" + method, json=payload,
                        headers={"Authorization": "Bearer " + self._token}, timeout=8, follow_redirects=False)
            except httpx.HTTPError:
                raise ConnectorError("SLACK_UNAVAILABLE") from None
            if response.status_code == 429:
                try:
                    delay = max(1, int(response.headers.get("Retry-After", "60")))
                except ValueError:
                    delay = 60
                error = RateLimited(delay)
                error.args = ("SLACK_RATE_LIMITED",)
                raise error
            if response.status_code != 200:
                raise ConnectorError("SLACK_HTTP_ERROR")
            try:
                result = response.json()
                if not isinstance(result, dict) or result.get("ok") is not True:
                    raise ValueError()
            except ValueError:
                raise ConnectorError("SLACK_API_ERROR") from None
            return result
        if self._client is not None:
            return await send(self._client)
        async with httpx.AsyncClient(trust_env=False) as client:
            return await send(client)


def make_slack_router(bridge, *, signing_secret=None, bot_token=None, client=None):
    router = APIRouter(prefix="/webhooks/slack")
    secret = signing_secret if signing_secret is not None else os.environ.get("SLACK_SIGNING_SECRET", "")
    api = SlackClient(bot_token if bot_token is not None else os.environ.get("SLACK_BOT_TOKEN", ""), client=client)

    async def verified_body(request):
        if not secret:
            raise HTTPException(503, "SLACK_SETUP_REQUIRED")
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > MAX_BODY:
                raise HTTPException(413, "SLACK_BODY_TOO_LARGE")
        body = bytes(body)
        if not verify_signature(secret, body, request.headers.get("x-slack-request-timestamp", ""),
                                request.headers.get("x-slack-signature", "")):
            raise HTTPException(401, "SLACK_INVALID_SIGNATURE")
        return body

    async def context(team, channel, user):
        if not all(isinstance(value, str) and value for value in (team, channel, user)):
            raise HTTPException(400, "SLACK_MISSING_CONTEXT")
        ctx = await bridge.slack_context(team, channel, user)
        if not ctx or not ctx.get("enabled") or user == ctx.get("bot_user_id"):
            return None
        # Verified IDs preserved for backend command permissions and identity lookups.
        return {**ctx, "team_id": team, "channel_id": channel, "user_id": user}

    async def enqueue(ctx, event_id, message, channel, *, kind="message", revision=None, metadata=None):
        ts = message.get("ts")
        text = message.get("text", "")
        if not isinstance(ts, str) or not isinstance(text, str) or len(text) > 20000:
            raise HTTPException(400, "SLACK_INVALID_MESSAGE")
        try:
            occurred = datetime.fromtimestamp(float(revision or ts), timezone.utc).isoformat()
        except (ValueError, OverflowError, OSError):
            raise HTTPException(400, "SLACK_INVALID_TIMESTAMP") from None
        return await bridge.enqueue_slack(
            context=ctx, event_id=event_id, source_object_id=f"{channel}:{ts}",
            revision=revision or ts, text=text, occurred_at=occurred,
            thread_id=message.get("thread_ts"), kind=kind,
            metadata={"source_actor_id": message.get("user"), **(metadata or {})})

    @router.post("/events")
    async def events(request: Request):
        try:
            payload = json.loads(await verified_body(request))
            if not isinstance(payload, dict):
                raise ValueError()
        except (ValueError, UnicodeDecodeError):
            raise HTTPException(400, "SLACK_INVALID_JSON") from None
        # Bound all bridge calls; never acknowledge durable enqueue failure as success.
        try:
            async with asyncio.timeout(2.5):
                if payload.get("type") == "url_verification":
                    challenge = payload.get("challenge")
                    if not isinstance(challenge, str) or len(challenge) > 1000:
                        raise HTTPException(400, "SLACK_INVALID_CHALLENGE")
                    return {"challenge": challenge}
                event = payload.get("event", {})
                if not isinstance(event, dict) or event.get("type") not in {"message", "app_mention"}:
                    return {"ok": True}
                subtype = event.get("subtype")
                if subtype not in {None, "message_changed", "message_deleted", "thread_broadcast"}:
                    return {"ok": True}
                message = event.get("message", {}) if subtype == "message_changed" else event
                if subtype == "message_deleted":
                    previous = event.get("previous_message", {})
                    message = {"ts": event.get("deleted_ts"), "user": previous.get("user"), "text": "",
                               "thread_ts": previous.get("thread_ts")}
                if not isinstance(message, dict) or message.get("bot_id") or message.get("subtype") == "bot_message":
                    return {"ok": True}
                user = (message.get("edited") or {}).get("user") or message.get("user")
                ctx = await context(payload.get("team_id"), event.get("channel"), user)
                if ctx is None:
                    return {"ok": True}
                event_id = payload.get("event_id")
                if not isinstance(event_id, str) or not event_id:
                    raise HTTPException(400, "SLACK_MISSING_EVENT_ID")
                revision = ((message.get("edited") or {}).get("ts")
                            or (event.get("event_ts") or event.get("ts") if subtype in {"message_changed", "message_deleted"}
                                else message.get("ts")))
                await enqueue(ctx, event_id, message, event["channel"],
                    kind=subtype or event["type"], revision=revision,
                    metadata={"retry_num": request.headers.get("x-slack-retry-num"),
                              "source_removed": subtype == "message_deleted"})
                return {"ok": True}
        except TimeoutError:
            raise HTTPException(503, "SLACK_QUEUE_TIMEOUT") from None

    async def form(request):
        try:
            fields = parse_qs((await verified_body(request)).decode("utf-8"), max_num_fields=50)
            if any(len(values) != 1 for values in fields.values()):
                raise ValueError()
            return {key: values[0] for key, values in fields.items()}
        except (ValueError, UnicodeDecodeError):
            raise HTTPException(400, "SLACK_INVALID_FORM") from None

    @router.post("/commands")
    async def commands(request: Request):
        fields = await form(request)
        try:
            async with asyncio.timeout(2.5):
                ctx = await context(fields.get("team_id"), fields.get("channel_id"), fields.get("user_id"))
                if ctx is None:
                    return message_blocks("Kênh chưa được quản trị viên bật hoặc tài khoản chưa được liên kết.")
                if fields.get("command") != "/followthrough":
                    raise HTTPException(400, "SLACK_UNKNOWN_COMMAND")
                text = fields.get("text", "").strip()
                command, _, argument = text.partition(" ")
                command = command or "help"
                if command not in {"help", "mine", "today", "project", "pause", "sync"}:
                    return message_blocks("Dùng: /followthrough help | mine | today | project | pause | sync")
                if command in {"pause", "sync"} and not ctx.get("is_admin"):
                    raise HTTPException(403, "SLACK_ADMIN_REQUIRED")
                result = await bridge.slack_command(ctx, command, argument)
                return {**result, "response_type": "ephemeral"}
        except TimeoutError:
            raise HTTPException(503, "SLACK_COMMAND_TIMEOUT") from None

    @router.post("/interactions")
    async def interactions(request: Request):
        fields = await form(request)
        try:
            payload = json.loads(fields.get("payload", ""))
            if not isinstance(payload, dict):
                raise ValueError()
            async with asyncio.timeout(2.5):
                team = payload.get("team", {}).get("id")
                user = payload.get("user", {}).get("id")
                channel = payload.get("channel", {}).get("id")
                kind = payload.get("type")
                if kind == "view_submission":
                    view = payload.get("view", {})
                    if view.get("callback_id") != "followthrough_capture_confirm":
                        raise HTTPException(400, "SLACK_UNKNOWN_VIEW")
                    data = json.loads(view.get("private_metadata", ""))
                    channel = data["channel"]
                    if data["user"] != user or data["team"] != team:
                        raise HTTPException(403, "SLACK_CONTEXT_MISMATCH")
                    ctx = await context(team, channel, user)
                    if ctx is None:
                        raise HTTPException(403, "SLACK_CHANNEL_DISABLED")
                    await enqueue(ctx, data["event_id"], data["message"], channel,
                                  kind="shortcut", metadata={"capture_actor_id": user})
                    return {}
                ctx = await context(team, channel, user)
                if ctx is None:
                    raise HTTPException(403, "SLACK_CHANNEL_DISABLED")
                if kind == "message_action" and payload.get("callback_id") == "followthrough_capture":
                    message = payload.get("message", {})
                    if message.get("bot_id") or message.get("subtype") == "bot_message":
                        return {}
                    # Keep metadata under Slack's 3000-character ceiling; fail, never truncate evidence.
                    data = {"team": team, "channel": channel, "user": user,
                            "event_id": "shortcut:" + hashlib.sha256(str(payload.get("trigger_id", "")).encode()).hexdigest(),
                            "message": {key: message.get(key) for key in ("ts", "user", "text", "thread_ts")}}
                    metadata = json.dumps(data, ensure_ascii=False)
                    if len(metadata) > 3000 or not payload.get("trigger_id"):
                        raise HTTPException(400, "SLACK_SHORTCUT_MESSAGE_TOO_LONG")
                    await api.call("views.open", {"trigger_id": payload["trigger_id"], "view": {
                        "type": "modal", "callback_id": "followthrough_capture_confirm",
                        "private_metadata": metadata,
                        "title": {"type": "plain_text", "text": "FOLLOWTHROUGH"},
                        "submit": {"type": "plain_text", "text": "Phân tích"},
                        "close": {"type": "plain_text", "text": "Hủy"},
                        "blocks": [{"type": "section", "text": {"type": "plain_text",
                            "text": "Xác nhận gửi tin nhắn này để phân tích cam kết. Kết quả tuân theo chính sách duyệt của workspace."}}]}})
                    return {}
                if kind == "block_actions":
                    actions = payload.get("actions", [])
                    if len(actions) != 1:
                        raise ValueError()
                    action = actions[0]
                    if action.get("action_id") not in {"followthrough_accept", "followthrough_edit", "followthrough_reject"}:
                        raise HTTPException(400, "SLACK_UNKNOWN_ACTION")
                    value = action.get("value", "")
                    if not isinstance(value, str) or len(value) > 2000:
                        raise ValueError()
                    return await bridge.slack_action(ctx, action["action_id"], value)
                raise HTTPException(400, "SLACK_UNSUPPORTED_INTERACTION")
        except (ValueError, KeyError, TypeError, AttributeError):
            raise HTTPException(400, "SLACK_INVALID_INTERACTION") from None
        except TimeoutError:
            raise HTTPException(503, "SLACK_INTERACTION_TIMEOUT") from None
        except RateLimited as exc:
            raise HTTPException(503, "SLACK_RATE_LIMITED", headers={"Retry-After": str(exc.retry_after)}) from None
        except ConnectorError:
            raise HTTPException(503, "SLACK_API_UNAVAILABLE") from None

    return router
