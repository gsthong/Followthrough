"""Opt-in periodic pull and minimal Slack feedback; no new queue/schema.

Delivery is at-most-once after durable intent: process death may lose a notice,
never blindly resend a notice whose remote outcome is unknown.
"""

import asyncio
import base64
import hashlib
import json
import os
import ssl
import struct
from datetime import UTC, datetime
from urllib.parse import urlsplit

from sqlalchemy import select

from app import trello_routes
from app.db import (
    ChannelRoute,
    IntegrationConnection,
    Job,
    Person,
    Proposal,
    SessionLocal,
    SourceEvent,
    Task,
    Workspace,
    now,
)


def _due(config, field, stamp, interval=60):
    previous = config.get(field)
    if not previous:
        return True
    try:
        parsed = datetime.fromisoformat(previous)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return (stamp - parsed).total_seconds() >= interval
    except (TypeError, ValueError):
        return False  # Invalid persisted clock state needs operator correction.


def _interval(config):
    value = config.get("pull_interval_seconds", 60)
    if isinstance(value, bool) or not isinstance(value, int):
        return 60
    return max(60, value)


def slack_client():
    from followthrough_connectors.slack import SlackClient

    token = os.getenv("SLACK_BOT_TOKEN")
    return SlackClient(token) if token else None


def _feedback(db, job, source):
    """IDs and current state only; never echo raw chats, titles or private URLs."""
    result = job.result or {}
    lines = []
    for model, key, label in (
        (Task, "task_ids", "Công việc"),
        (Proposal, "proposal_ids", "Đề xuất"),
    ):
        ids = result.get(key, [])
        if not isinstance(ids, list):
            continue
        for row_id in ids[:5]:
            if not isinstance(row_id, str):
                continue
            row = db.scalar(
                select(model).where(
                    model.id == row_id,
                    model.workspace_id == source.workspace_id,
                    model.project_id == source.project_id,
                )
            )
            if row:
                state = row.status
                lines.append(f"{label} {row.id}: {state}")
    if not lines:
        return None
    # Channel deep link; exact source identity stays in thread_ts and displayed source ID.
    team = source.data.get("slack_team_id")
    if not isinstance(team, str) or not team.isalnum():
        return None
    from urllib.parse import urlencode

    evidence_url = "https://slack.com/app_redirect?" + urlencode(
        {
            "team": team,
            "channel": source.channel_id,
        }
    )
    text = "FOLLOWTHROUGH đã xử lý nguồn; trạng thái hiện tại:\n" + "\n".join(lines)
    return {
        "channel": source.channel_id,
        "thread_ts": source.thread_id or source.source_object_id.rsplit(":", 1)[-1],
        "text": text,
        "unfurl_links": False,
        "unfurl_media": False,
        "blocks": [
            {"type": "section", "text": {"type": "plain_text", "text": text}},
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "Nguồn bằng chứng"},
                        "url": evidence_url,
                    }
                ],
            },
        ],
    }


async def run_once(factory=SessionLocal, now_fn=now):
    stamp = now_fn()
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=UTC)
    counts = {"pulls": 0, "notifications": 0, "errors": 0}
    # Persist due reservation before await; failed reads retry only after interval.
    with factory() as db:
        ids = db.scalars(
            select(IntegrationConnection.id)
            .where(
                IntegrationConnection.provider == "trello",
                IntegrationConnection.status == "connected",
            )
            .order_by(IntegrationConnection.id)
            .limit(100)
        ).all()
    for connection_id in ids:
        with factory() as db:
            connection = db.scalar(
                select(IntegrationConnection)
                .where(IntegrationConnection.id == connection_id)
                .with_for_update(skip_locked=True)
            )
            if not connection or connection.config.get("auto_pull") is not True:
                continue
            config = connection.config
            if not config.get("done_list_id") or not _due(
                config, "last_pull_at", stamp, _interval(config)
            ):
                continue
            workspace = db.get(Workspace, connection.workspace_id)
            person = db.scalar(
                select(Person)
                .where(Person.workspace_id == connection.workspace_id, Person.role == "admin")
                .order_by(Person.id)
                .limit(1)
            )
            # Existing pull route resolves first connected Trello connection per tenant.
            first = db.scalar(
                select(IntegrationConnection).where(
                    IntegrationConnection.workspace_id == connection.workspace_id,
                    IntegrationConnection.provider == "trello",
                    IntegrationConnection.status == "connected",
                )
            )
            if not workspace or workspace.synthetic or not person or first.id != connection.id:
                continue
            connection.config = {**config, "last_pull_at": stamp.isoformat()}
            db.commit()
            try:
                await trello_routes.pull(context={"workspace": workspace, "person": person}, db=db)
                counts["pulls"] += 1
            except Exception:
                db.rollback()
                counts["errors"] += 1

    client = slack_client()
    if client is None:
        return counts
    # JSON status excludes sent/inflight/uncertain rows across process restarts.
    with factory() as db:
        job_ids = db.scalars(
            select(Job.id)
            .join(SourceEvent, Job.source_event_id == SourceEvent.id)
            .join(
                IntegrationConnection,
                (IntegrationConnection.workspace_id == Job.workspace_id)
                & (
                    IntegrationConnection.external_workspace_id
                    == SourceEvent.data["slack_team_id"].as_string()
                ),
            )
            .where(
                SourceEvent.provider == "slack",
                IntegrationConnection.provider == "slack",
                IntegrationConnection.status == "connected",
                IntegrationConnection.config["notify_results"].as_boolean().is_(True),
                Job.state == "succeeded",
                Job.result["notification_status"].as_string().is_(None),
            )
            .order_by(Job.id)
            .limit(200)
        ).all()
    for job_id in job_ids:
        with factory() as db:
            job = db.scalar(select(Job).where(Job.id == job_id).with_for_update(skip_locked=True))
            if not job or (job.result or {}).get("notification_status"):
                continue
            source = db.get(SourceEvent, job.source_event_id)
            if not source or source.provider != "slack" or source.workspace_id != job.workspace_id:
                continue
            workspace = db.get(Workspace, job.workspace_id)
            team = source.data.get("slack_team_id")
            connection = db.scalar(
                select(IntegrationConnection)
                .where(
                    IntegrationConnection.workspace_id == job.workspace_id,
                    IntegrationConnection.provider == "slack",
                    IntegrationConnection.external_workspace_id == team,
                    IntegrationConnection.status == "connected",
                )
                .with_for_update(skip_locked=True)
            )
            if (
                not connection
                or connection.config.get("notify_results") is not True
                or not workspace
                or (workspace.synthetic and not connection.config.get("socket_mode"))
            ):
                continue
            route = db.scalar(
                select(ChannelRoute).where(
                    ChannelRoute.workspace_id == job.workspace_id,
                    ChannelRoute.provider == "slack",
                    ChannelRoute.external_workspace_id == team,
                    ChannelRoute.channel_id == source.channel_id,
                    ChannelRoute.project_id == source.project_id,
                    ChannelRoute.enabled.is_(True),
                )
            )
            if not route or not _due(connection.config, "last_notification_at", stamp):
                continue
            payload = _feedback(db, job, source)
            if payload is None:
                job.result = {**(job.result or {}), "notification_status": "skipped"}
                db.commit()
                continue
            job.result = {
                **job.result,
                "notification_status": "inflight",
                "notification_intent_at": stamp.isoformat(),
            }
            connection.config = {**connection.config, "last_notification_at": stamp.isoformat()}
            db.commit()
        status = "sent"
        try:
            # Resolve official message permalink, never invent URL from message timestamps.
            from urllib.parse import urlsplit

            link = await client.call(
                "chat.getPermalink",
                {
                    "channel": payload["channel"],
                    "message_ts": source.source_object_id.rsplit(":", 1)[-1],
                },
            )
            permalink = link.get("permalink", "")
            parsed = urlsplit(permalink)
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or not parsed.hostname.endswith(".slack.com")
            ):
                raise ValueError("INVALID_SLACK_PERMALINK")
            payload["blocks"][1]["elements"][0]["url"] = permalink
            await client.call("chat.postMessage", payload)
            counts["notifications"] += 1
        except Exception:
            # Includes429: no automatic retry without a persisted bounded retry policy.
            status = "uncertain"
            counts["errors"] += 1
        with factory() as db:
            job = db.scalar(select(Job).where(Job.id == job_id).with_for_update())
            if job and (job.result or {}).get("notification_status") == "inflight":
                job.result = {**job.result, "notification_status": status}
                db.commit()
        break  # At most one message per worker tick; per-connection cap60s.
    return counts


def _ws_encode_frame(data: bytes, opcode: int = 0x1) -> bytes:
    mask_key = os.urandom(4)
    length = len(data)
    header = bytearray([0x80 | (opcode & 0x0F)])
    if length < 126:
        header.append(0x80 | length)
    elif length < 65536:
        header.append(0x80 | 126)
        header.extend(struct.pack("!H", length))
    else:
        header.append(0x80 | 127)
        header.extend(struct.pack("!Q", length))
    header.extend(mask_key)
    masked = bytes(b ^ mask_key[i % 4] for i, b in enumerate(data))
    return bytes(header) + masked


async def _ws_read_frame(reader: asyncio.StreamReader) -> tuple[int, bytes]:
    first_two = await reader.readexactly(2)
    opcode = first_two[0] & 0x0F
    masked = bool(first_two[1] & 0x80)
    length = first_two[1] & 0x7F
    if length == 126:
        length = struct.unpack("!H", await reader.readexactly(2))[0]
    elif length == 127:
        length = struct.unpack("!Q", await reader.readexactly(8))[0]
    if length > 2 * 1024 * 1024:
        raise ValueError("WS_FRAME_TOO_LARGE")
    mask_key = await reader.readexactly(4) if masked else b""
    payload = await reader.readexactly(length)
    if masked:
        payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
    return opcode, payload


async def _ensure_latest_workspace_bound(team_id: str):
    from app.db import SessionToken
    from app.integration_bridge import bind_slack_workspace_db, slack_get

    auth = await slack_get("auth.test")
    if auth.get("team_id") != team_id:
        return
    with SessionLocal() as db:
        existing = db.scalar(
            select(IntegrationConnection).where(
                IntegrationConnection.provider == "slack",
                IntegrationConnection.external_workspace_id == team_id,
                IntegrationConnection.status == "connected",
            )
        )
        if existing:
            return
        latest_session = db.scalar(
            select(SessionToken).order_by(SessionToken.expires_at.desc()).limit(1)
        )
        workspace = (
            db.get(Workspace, latest_session.workspace_id)
            if latest_session
            else db.scalar(select(Workspace).limit(1))
        )
        if not workspace:
            return
        person = db.scalar(
            select(Person).where(Person.workspace_id == workspace.id).limit(1)
        )
        if person:
            bind_slack_workspace_db(db, workspace, person, auth)


async def _handle_socket_envelope(bridge, envelope: dict) -> dict | None:
    from followthrough_connectors.slack import message_blocks

    env_type = envelope.get("type")
    payload = envelope.get("payload") or {}
    if env_type == "events_api":
        event = payload.get("event") or {}
        if event.get("type") not in {"message", "app_mention"}:
            return None
        subtype = event.get("subtype")
        if subtype not in {None, "message_changed", "message_deleted", "thread_broadcast"}:
            return None
        message = event.get("message") or {} if subtype == "message_changed" else event
        if subtype == "message_deleted":
            prev = event.get("previous_message") or {}
            message = {
                "ts": event.get("deleted_ts"),
                "user": prev.get("user"),
                "text": "",
                "thread_ts": prev.get("thread_ts"),
            }
        if message.get("bot_id") or message.get("subtype") == "bot_message":
            return None
        team_id = payload.get("team_id")
        channel_id = event.get("channel")
        user_id = (message.get("edited") or {}).get("user") or message.get("user")
        if not all(isinstance(v, str) and v for v in (team_id, channel_id, user_id)):
            return None
        await _ensure_latest_workspace_bound(team_id)
        ctx = await bridge.slack_context(team_id, channel_id, user_id)
        if not ctx or not ctx.get("enabled") or user_id == ctx.get("bot_user_id"):
            return None
        ts = message.get("ts")
        text = message.get("text", "")
        revision = (
            (message.get("edited") or {}).get("ts")
            or (
                event.get("event_ts") or event.get("ts")
                if subtype in {"message_changed", "message_deleted"}
                else ts
            )
        )
        occurred = datetime.fromtimestamp(float(revision or ts), UTC).isoformat()
        await bridge.enqueue_slack(
            context=ctx,
            event_id=payload.get("event_id") or f"socket:{channel_id}:{ts}",
            source_object_id=f"{channel_id}:{ts}",
            revision=str(revision or ts),
            text=text,
            occurred_at=occurred,
            thread_id=message.get("thread_ts"),
            kind=subtype or event.get("type", "message"),
            metadata={
                "source_actor_id": message.get("user"),
                "source_removed": subtype == "message_deleted",
            },
        )
        return None
    if env_type == "slash_commands":
        team_id = payload.get("team_id")
        channel_id = payload.get("channel_id")
        user_id = payload.get("user_id")
        if not all(isinstance(v, str) and v for v in (team_id, channel_id, user_id)):
            return message_blocks("Thiếu thông tin kênh hoặc người dùng Slack.")
        await _ensure_latest_workspace_bound(team_id)
        ctx = await bridge.slack_context(team_id, channel_id, user_id)
        if not ctx:
            return message_blocks("Kênh chưa được bật hoặc chưa liên kết với không gian FOLLOWTHROUGH.")
        raw_text = (payload.get("text") or "").strip()
        cmd, _, arg = raw_text.partition(" ")
        cmd = cmd or "help"
        if cmd not in {"help", "mine", "today", "project", "pause", "sync"}:
            return message_blocks("Dùng: /followthrough help | mine | today | project | pause | sync")
        res = await bridge.slack_command(ctx, cmd, arg)
        return {**res, "response_type": "ephemeral"}
    if env_type == "interactive":
        team_id = (payload.get("team") or {}).get("id")
        user_id = (payload.get("user") or {}).get("id")
        channel_id = (payload.get("channel") or {}).get("id")
        kind = payload.get("type")
        if kind == "view_submission":
            view = payload.get("view") or {}
            data = json.loads(view.get("private_metadata") or "{}")
            channel_id = data.get("channel")
            await _ensure_latest_workspace_bound(team_id)
            ctx = await bridge.slack_context(team_id, channel_id, user_id)
            if ctx and data.get("message"):
                msg = data["message"]
                ts = msg.get("ts")
                occurred = datetime.fromtimestamp(float(ts), UTC).isoformat()
                await bridge.enqueue_slack(
                    context=ctx,
                    event_id=data.get("event_id") or f"shortcut:{channel_id}:{ts}",
                    source_object_id=f"{channel_id}:{ts}",
                    revision=str(ts),
                    text=msg.get("text", ""),
                    occurred_at=occurred,
                    thread_id=msg.get("thread_ts"),
                    kind="shortcut",
                    metadata={"source_actor_id": msg.get("user"), "capture_actor_id": user_id},
                )
            return {}
        if not all(isinstance(v, str) and v for v in (team_id, channel_id, user_id)):
            return {}
        await _ensure_latest_workspace_bound(team_id)
        ctx = await bridge.slack_context(team_id, channel_id, user_id)
        if not ctx:
            return {}
        if kind == "message_action" and payload.get("callback_id") == "followthrough_capture":
            msg = payload.get("message") or {}
            if msg.get("bot_id") or msg.get("subtype") == "bot_message":
                return {}
            data = {
                "team": team_id,
                "channel": channel_id,
                "user": user_id,
                "event_id": "shortcut:" + hashlib.sha256(str(payload.get("trigger_id", "")).encode()).hexdigest(),
                "message": {k: msg.get(k) for k in ("ts", "user", "text", "thread_ts")},
            }
            client = slack_client()
            if client and payload.get("trigger_id"):
                await client.call(
                    "views.open",
                    {
                        "trigger_id": payload["trigger_id"],
                        "view": {
                            "type": "modal",
                            "callback_id": "followthrough_capture_confirm",
                            "private_metadata": json.dumps(data, ensure_ascii=False),
                            "title": {"type": "plain_text", "text": "FOLLOWTHROUGH"},
                            "submit": {"type": "plain_text", "text": "Phân tích"},
                            "close": {"type": "plain_text", "text": "Hủy"},
                            "blocks": [
                                {
                                    "type": "section",
                                    "text": {
                                        "type": "plain_text",
                                        "text": "Xác nhận gửi tin nhắn này để trích xuất cam kết vào FOLLOWTHROUGH.",
                                    },
                                }
                            ],
                        },
                    },
                )
            return {}
        if kind == "block_actions":
            actions = payload.get("actions") or []
            if len(actions) == 1:
                act = actions[0]
                return await bridge.slack_action(ctx, act.get("action_id", ""), act.get("value", ""))
    return None


async def socket_mode_session(app_token: str, bridge):
    import httpx

    async with httpx.AsyncClient(timeout=15, trust_env=False) as http:
        resp = await http.post(
            "https://slack.com/api/apps.connections.open",
            headers={"Authorization": f"Bearer {app_token}"},
        )
        data = resp.json()
        if not data.get("ok") or not data.get("url"):
            await asyncio.sleep(10)
            return
        wss_url = data["url"]
    parsed = urlsplit(wss_url)
    host = parsed.hostname
    port = parsed.port or 443
    path = parsed.path + (f"?{parsed.query}" if parsed.query else "")
    ssl_ctx = ssl.create_default_context()
    reader, writer = await asyncio.open_connection(host, port, ssl=ssl_ctx, server_hostname=host)
    try:
        ws_key = base64.b64encode(os.urandom(16)).decode("ascii")
        handshake = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {ws_key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        writer.write(handshake.encode("ascii"))
        await writer.drain()
        status_line = await reader.readline()
        if b"101" not in status_line:
            return
        while True:
            line = await reader.readline()
            if line in (b"\r\n", b"\n", b""):
                break
        while True:
            opcode, raw_payload = await _ws_read_frame(reader)
            if opcode == 0x8:  # Close
                break
            if opcode == 0x9:  # Ping -> Pong
                writer.write(_ws_encode_frame(raw_payload, opcode=0xA))
                await writer.drain()
                continue
            if opcode != 0x1:
                continue
            envelope = json.loads(raw_payload.decode("utf-8"))
            if envelope.get("type") == "disconnect":
                break
            env_id = envelope.get("envelope_id")
            if env_id:
                ack_payload = None
                try:
                    ack_payload = await _handle_socket_envelope(bridge, envelope)
                except Exception:
                    ack_payload = None
                ack = {"envelope_id": env_id}
                if ack_payload is not None:
                    ack["payload"] = ack_payload
                writer.write(_ws_encode_frame(json.dumps(ack).encode("utf-8"), opcode=0x1))
                await writer.drain()
    finally:
        writer.close()


async def _periodic_loop():
    while True:
        try:
            await run_once()
        except Exception:
            pass
        await asyncio.sleep(3)


async def _socket_loop():
    from app.integration_bridge import SlackBridge

    bridge = SlackBridge()
    while True:
        app_token = os.getenv("SLACK_APP_TOKEN", "").strip()
        bot_token = os.getenv("SLACK_BOT_TOKEN", "").strip()
        if not app_token or not bot_token:
            await asyncio.sleep(10)
            continue
        try:
            await socket_mode_session(app_token, bridge)
        except Exception:
            await asyncio.sleep(3)


def main():
    async def runner():
        await asyncio.gather(_periodic_loop(), _socket_loop())

    asyncio.run(runner())


if __name__ == "__main__":
    main()
