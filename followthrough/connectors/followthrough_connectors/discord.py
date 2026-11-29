"""Official bot-only Discord REST v10; Gateway transport belongs to maintained SDK.

Docs checked: https://docs.discord.com/developers/resources/message.md and
https://docs.discord.com/developers/events/gateway.md. MESSAGE_CONTENT privileged
intent must be enabled/approved where required; empty content is not full history.
Caller owns explicit guild/channel/user enrollment, durable dedup and send intents.
"""

from datetime import datetime, timezone
import hashlib
import json
import math
import re
from uuid import UUID

import httpx


class DiscordError(Exception):
    pass


class DiscordSendUncertain(DiscordError):
    pass


class DiscordRateLimited(DiscordError):
    def __init__(self, retry_after=60):
        self.retry_after = retry_after
        super().__init__("DISCORD_RATE_LIMITED")


def _snowflake(value):
    if not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]{0,19}", value) or int(value) >= 2**64:
        raise ValueError("DISCORD_INVALID_ID")
    return value


def buttons(object_id, version, *, proposal=True):
    canonical = str(UUID(str(object_id)))
    if isinstance(version, bool) or not isinstance(version, int) or version < 0:
        raise ValueError("DISCORD_INVALID_VERSION")
    actions = (("a", "Chấp nhận"), ("r", "Từ chối")) if proposal else (("v", "Xem"), ("u", "Hoàn tác"))
    output = []
    for action, label in actions:
        custom_id = f"{action}:{canonical}:{version}"
        if len(custom_id) > 100:
            raise ValueError("DISCORD_CUSTOM_ID_TOO_LONG")
        output.append({"type": 2, "style": 2, "label": label, "custom_id": custom_id})
    return [{"type": 1, "components": output}]


class DiscordClient:
    def __init__(self, bot_token, *, client=None):
        if not isinstance(bot_token, str) or not bot_token or not re.fullmatch(r"[A-Za-z0-9_.-]+", bot_token):
            raise ValueError("DISCORD_SETUP_REQUIRED")
        self._token = bot_token
        self._owned_client = client is None
        self._client = client or httpx.AsyncClient(trust_env=False, follow_redirects=False)

    async def aclose(self):
        if self._owned_client:
            await self._client.aclose()

    async def _request(self, method, path, *, payload=None):
        uncertain = method == "POST"
        try:
            async with self._client.stream(method, "https://discord.com/api/v10" + path,
                    headers={"Authorization": "Bot " + self._token}, json=payload,
                    timeout=10, follow_redirects=False) as response:
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > 1024 * 1024:
                        if uncertain:
                            raise DiscordSendUncertain("DISCORD_SEND_OUTCOME_UNKNOWN")
                        raise DiscordError("DISCORD_RESPONSE_TOO_LARGE")
            try:
                data = json.loads(body)
            except ValueError:
                if uncertain:
                    raise DiscordSendUncertain("DISCORD_SEND_OUTCOME_UNKNOWN") from None
                raise DiscordError("DISCORD_INVALID_RESPONSE") from None
            if response.status_code == 429:
                delay = data.get("retry_after", 60) if isinstance(data, dict) else 60
                if isinstance(delay, bool) or not isinstance(delay, (int, float)) or not math.isfinite(delay) or delay <= 0:
                    delay = 60
                raise DiscordRateLimited(delay)
            if response.status_code >= 500 and uncertain:
                raise DiscordSendUncertain("DISCORD_SEND_OUTCOME_UNKNOWN")
            if not 200 <= response.status_code < 300:
                raise DiscordError(f"DISCORD_HTTP_{response.status_code}")
            if not isinstance(data, dict):
                if uncertain:
                    raise DiscordSendUncertain("DISCORD_SEND_OUTCOME_UNKNOWN")
                raise DiscordError("DISCORD_INVALID_RESPONSE")
            return data
        except httpx.HTTPError:
            if uncertain:
                raise DiscordSendUncertain("DISCORD_SEND_OUTCOME_UNKNOWN") from None
            raise DiscordError("DISCORD_UNAVAILABLE") from None

    async def verify(self):
        result = await self._request("GET", "/users/@me")
        if result.get("bot") is not True:
            raise DiscordError("DISCORD_BOT_REQUIRED")
        _snowflake(result.get("id"))
        return result

    async def get_channel(self, channel_id, *, guild_id):
        _snowflake(guild_id)
        result = await self._request("GET", f"/channels/{_snowflake(channel_id)}")
        if result.get("id") != channel_id or result.get("guild_id") != guild_id:
            raise DiscordError("DISCORD_GUILD_CHANNEL_MISMATCH")
        return result

    async def send_message(self, channel_id, content, *, nonce=None, components=None):
        _snowflake(channel_id)
        if not isinstance(content, str) or not 1 <= len(content) <= 2000:
            raise ValueError("DISCORD_INVALID_CONTENT")
        payload = {"content": content, "allowed_mentions": {"parse": [], "replied_user": False}, "tts": False}
        if nonce is not None:
            if not isinstance(nonce, str) or not 1 <= len(nonce) <= 25:
                raise ValueError("DISCORD_INVALID_NONCE")
            payload.update(nonce=nonce, enforce_nonce=True)
        if components is not None:
            if not isinstance(components, list) or len(components) > 5:
                raise ValueError("DISCORD_INVALID_COMPONENTS")
            for row in components:
                if not isinstance(row, dict) or set(row) != {"type", "components"} or row["type"] != 1:
                    raise ValueError("DISCORD_INVALID_COMPONENTS")
                items = row["components"]
                if not isinstance(items, list) or not 1 <= len(items) <= 5:
                    raise ValueError("DISCORD_INVALID_COMPONENTS")
                for item in items:
                    if (not isinstance(item, dict) or set(item) != {"type", "style", "label", "custom_id"}
                            or item["type"] != 2 or item["style"] not in {1, 2, 3, 4}
                            or not isinstance(item["label"], str) or not 1 <= len(item["label"]) <= 80
                            or not isinstance(item["custom_id"], str) or not 1 <= len(item["custom_id"]) <= 100):
                        raise ValueError("DISCORD_INVALID_COMPONENTS")
            payload["components"] = components
        result = await self._request("POST", f"/channels/{channel_id}/messages", payload=payload)
        try:
            _snowflake(result.get("id"))
            if result.get("channel_id") != channel_id:
                raise ValueError()
        except ValueError:
            raise DiscordSendUncertain("DISCORD_SEND_OUTCOME_UNKNOWN") from None
        return result


def normalize_gateway_event(envelope):
    """Guild message data only. Never identifies a thread from message reply alone.

    Missing author/time/content on partial edit requires authorized read or review.
    Delete has no deletion timestamp: occurred_at stays None, never message creation time.
    Gateway sequence is NOT globally unique across sessions; digest supplies stable data identity.
    """
    if not isinstance(envelope, dict) or envelope.get("op", 0) != 0:
        return None
    event_type, data = envelope.get("t"), envelope.get("d")
    if event_type not in {"MESSAGE_CREATE", "MESSAGE_UPDATE", "MESSAGE_DELETE"} or not isinstance(data, dict):
        return None
    try:
        guild, channel, message = (_snowflake(data.get(key)) for key in ("guild_id", "channel_id", "id"))
    except ValueError:
        return None
    author = data.get("author")
    if data.get("webhook_id") or (isinstance(author, dict) and author.get("bot")):
        return None
    user = author.get("id") if isinstance(author, dict) else None
    if user is not None:
        try:
            _snowflake(user)
        except ValueError:
            return None
    deleted = event_type == "MESSAGE_DELETE"
    stamp = data.get("edited_timestamp") if event_type == "MESSAGE_UPDATE" else data.get("timestamp")
    occurred = None
    if isinstance(stamp, str):
        try:
            parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if parsed.tzinfo is not None:
                occurred = parsed.astimezone(timezone.utc).isoformat()
        except ValueError:
            pass
    text = data.get("content")
    if text is not None and (not isinstance(text, str) or len(text) > 20000):
        return None
    partial = not deleted and (text is None or user is None or occurred is None)
    if event_type == "MESSAGE_CREATE" and partial:
        return None
    reference = data.get("message_reference")
    forwarded = isinstance(reference, dict) and reference.get("type") == 1
    digest = hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    revision = "deleted" if deleted else occurred or "partial:" + digest
    return {"event_id": f"{event_type}:{guild}:{channel}:{message}:{digest}",
            "source_object_id": f"{channel}:{message}", "revision": revision,
            "guild_id": guild, "channel_id": channel, "user_id": user,
            "text": "" if deleted else text, "occurred_at": occurred,
            "thread_id": None, "kind": "message_deleted" if deleted else "message_partial" if partial else "message_changed" if event_type == "MESSAGE_UPDATE" else "message",
            "metadata": {"requires_read": partial, "source_removed": deleted,
                         "forwarded": forwarded, "ownership_uncertain": forwarded,
                         "reply_to_message_id": reference.get("message_id") if isinstance(reference, dict) else None,
                         "gateway_sequence": envelope.get("s"), "content_unavailable": not deleted and text == ""}}
