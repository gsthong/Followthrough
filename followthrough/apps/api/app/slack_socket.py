"""Authenticated Slack SDK Socket Mode transport; never enroll tenants implicitly.

Official: https://docs.slack.dev/apis/events-api/using-socket-mode/
SDK supplies authenticated envelopes; durable bridge success precedes envelope ACK.
"""

import asyncio
from datetime import UTC, datetime

from followthrough_connectors.slack import message_blocks


class InvalidEnvelope(ValueError):
    pass


def _context_fields(payload, *, interactive=False):
    if interactive:
        values = tuple((payload.get(key) or {}).get("id") for key in ("team", "channel", "user"))
    else:
        values = tuple(payload.get(key) for key in ("team_id", "channel_id", "user_id"))
    if not all(isinstance(value, str) and value for value in values):
        raise InvalidEnvelope("SLACK_MISSING_CONTEXT")
    return values


async def _context(bridge, team, channel, user):
    ctx = await bridge.slack_context(team, channel, user)
    if not ctx or not ctx.get("enabled") or user == ctx.get("bot_user_id"):
        return None
    return {**ctx, "team_id": team, "channel_id": channel, "user_id": user}


def _update_slack_message(web_client, payload, result):
    if web_client is None:
        return
    channel_id = (payload.get("channel") or {}).get("id") or (payload.get("container") or {}).get(
        "channel_id"
    )
    message = payload.get("message") or {}
    message_ts = message.get("ts") or (payload.get("container") or {}).get("message_ts")
    if (
        not isinstance(channel_id, str)
        or not channel_id
        or not isinstance(message_ts, str)
        or not message_ts
    ):
        return
    url_buttons = []
    for block in message.get("blocks") or []:
        if isinstance(block, dict) and block.get("type") == "actions":
            for el in block.get("elements") or []:
                if isinstance(el, dict) and el.get("url") and not el.get("action_id"):
                    url_buttons.append(el)
    text = str(result.get("text") or "Đã ghi nhận thao tác.")[:3000]
    blocks = [{"type": "section", "text": {"type": "plain_text", "text": text}}]
    if url_buttons:
        blocks.append({"type": "actions", "elements": url_buttons[:5]})
    try:
        web_client.chat_update(
            channel=channel_id,
            ts=message_ts,
            text=text,
            blocks=blocks,
        )
    except Exception:
        # Never block Socket Mode ACK or leak SDK payloads if chat_update fails.
        return


async def dispatch(bridge, request, *, web_client=None):
    payload = request.payload
    if not isinstance(payload, dict):
        raise InvalidEnvelope("SLACK_INVALID_PAYLOAD")
    if request.type == "events_api":
        event = payload.get("event")
        if not isinstance(event, dict) or event.get("type") not in {"message", "app_mention"}:
            return None
        subtype = event.get("subtype")
        if subtype not in {None, "message_changed", "message_deleted", "thread_broadcast"}:
            return None
        message = event.get("message") if subtype == "message_changed" else event
        if subtype == "message_deleted":
            previous = event.get("previous_message") or {}
            message = {
                "ts": event.get("deleted_ts"),
                "user": previous.get("user"),
                "text": "",
                "thread_ts": previous.get("thread_ts"),
            }
        if not isinstance(message, dict):
            raise InvalidEnvelope("SLACK_INVALID_MESSAGE")
        if message.get("bot_id") or message.get("subtype") == "bot_message":
            return None
        edited = message.get("edited") or {}
        team, channel = payload.get("team_id"), event.get("channel")
        user = edited.get("user") or message.get("user")
        if not all(isinstance(value, str) and value for value in (team, channel, user)):
            raise InvalidEnvelope("SLACK_MISSING_CONTEXT")
        ctx = await _context(bridge, team, channel, user)
        if ctx is None:
            return None
        ts, text, event_id = message.get("ts"), message.get("text", ""), payload.get("event_id")
        if (
            not isinstance(ts, str)
            or not isinstance(text, str)
            or len(text) > 20000
            or not isinstance(event_id, str)
            or not event_id
        ):
            raise InvalidEnvelope("SLACK_INVALID_MESSAGE")
        revision = edited.get("ts") or (
            event.get("event_ts") or event.get("ts")
            if subtype in {"message_changed", "message_deleted"}
            else ts
        )
        try:
            occurred = datetime.fromtimestamp(float(revision or ts), UTC).isoformat()
        except (ValueError, TypeError, OverflowError, OSError):
            raise InvalidEnvelope("SLACK_INVALID_TIMESTAMP") from None
        await bridge.enqueue_slack(
            context=ctx,
            event_id=event_id,
            source_object_id=f"{channel}:{ts}",
            revision=str(revision or ts),
            text=text,
            occurred_at=occurred,
            thread_id=message.get("thread_ts"),
            kind=subtype or event["type"],
            metadata={
                "source_actor_id": message.get("user"),
                "source_removed": subtype == "message_deleted",
            },
        )
        return None
    if request.type == "slash_commands":
        team, channel, user = _context_fields(payload)
        ctx = await _context(bridge, team, channel, user)
        if ctx is None:
            return message_blocks("Kênh chưa bật hoặc tài khoản chưa được liên kết.")
        if payload.get("command") != "/followthrough":
            raise InvalidEnvelope("SLACK_UNKNOWN_COMMAND")
        text = payload.get("text", "")
        if not isinstance(text, str) or len(text) > 20000:
            raise InvalidEnvelope("SLACK_INVALID_COMMAND")
        command, _, argument = text.strip().partition(" ")
        command = command or "help"
        if command not in {"help", "mine", "today", "project", "pause", "sync"}:
            return message_blocks(
                "Dùng: /followthrough help | mine | today | project | pause | sync"
            )
        if command in {"pause", "sync"} and not ctx.get("is_admin"):
            return message_blocks("Chỉ quản trị viên có thể dùng lệnh này.")
        return {**await bridge.slack_command(ctx, command, argument), "response_type": "ephemeral"}
    if request.type == "interactive":
        # Message shortcuts and modals remain supported via verified HTTP receiver.
        # Socket Mode must never capture a shortcut without confirmation.
        if payload.get("type") in {"message_action", "shortcut", "view_submission"}:
            return message_blocks(
                "Shortcut qua Socket Mode chưa được hỗ trợ. Dùng channel đã bật hoặc /followthrough."
            )
        if payload.get("type") != "block_actions":
            raise InvalidEnvelope("SLACK_UNSUPPORTED_INTERACTION")
        team, channel, user = _context_fields(payload, interactive=True)
        ctx = await _context(bridge, team, channel, user)
        if ctx is None:
            return message_blocks("Kênh chưa bật hoặc tài khoản chưa được liên kết.")
        actions = payload.get("actions")
        if not isinstance(actions, list) or len(actions) != 1 or not isinstance(actions[0], dict):
            raise InvalidEnvelope("SLACK_INVALID_ACTION")
        action = actions[0]
        if action.get("action_id") not in {
            "followthrough_accept",
            "followthrough_edit",
            "followthrough_reject",
        }:
            raise InvalidEnvelope("SLACK_UNKNOWN_ACTION")
        value = action.get("value", "")
        if not isinstance(value, str) or len(value) > 2000:
            raise InvalidEnvelope("SLACK_INVALID_ACTION")
        from fastapi import HTTPException

        try:
            return await bridge.slack_action(ctx, action["action_id"], value)
        except HTTPException as exc:
            if exc.status_code == 409:
                return message_blocks(
                    "Đề xuất đã được xử lý hoặc phiên bản đã thay đổi. Mở Hub để xem trạng thái hiện tại."
                )
            raise
    return None


def handle_request(client, request, bridge, *, response_factory=None, web_client=None):
    """SDK listener runs on its worker thread, not an existing asyncio event loop."""
    if not getattr(request, "envelope_id", None):
        return False

    async def bounded():
        return await asyncio.wait_for(dispatch(bridge, request, web_client=web_client), timeout=2.5)

    try:
        payload = asyncio.run(bounded())
        if response_factory is None:
            from slack_sdk.socket_mode.response import SocketModeResponse

            response_factory = SocketModeResponse
        response = response_factory(
            envelope_id=request.envelope_id,
            payload=payload if getattr(request, "accepts_response_payload", False) else None,
        )
        client.send_socket_mode_response(response)
        # Mutation is durable and ACK sent. Slow UI refresh must never trigger replay.
        if (
            web_client is not None
            and request.type == "interactive"
            and request.payload.get("type") == "block_actions"
            and isinstance(payload, dict)
        ):
            import threading

            updater = threading.Thread(
                target=_update_slack_message,
                args=(web_client, request.payload, payload),
                daemon=True,
            )
            updater.start()
            updater.join(timeout=1.5)
        return True
    except Exception:
        # No ACK after durable-queue failure or timeout; Slack can redeliver.
        # Never log SDK exceptions: they may contain URLs, tokens or raw payloads.
        return False


def run(app_token, bot_token, bridge):
    """Blocking worker entry. Caller supplies secrets; SDK owns websocket protocol."""
    import logging
    import threading

    from slack_sdk.socket_mode import SocketModeClient
    from slack_sdk.web import WebClient

    logger = logging.getLogger("followthrough.slack_socket")
    logger.handlers = [logging.NullHandler()]
    logger.propagate = False
    client = SocketModeClient(
        app_token=app_token, web_client=WebClient(token=bot_token, logger=logger), logger=logger
    )
    client.socket_mode_request_listeners.append(
        lambda sdk, request: handle_request(sdk, request, bridge, web_client=client.web_client)
    )
    try:
        client.connect()
        threading.Event().wait()
    finally:
        client.close()
