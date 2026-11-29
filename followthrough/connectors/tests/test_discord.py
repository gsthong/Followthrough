"""Offline fake HTTP/Gateway payload contracts; not live Discord integration."""
import asyncio
import json

import httpx
import pytest

from followthrough_connectors.discord import (
    DiscordClient, DiscordError, DiscordRateLimited, DiscordSendUncertain,
    buttons, normalize_gateway_event,
)

TOKEN = "synthetic.bot.token"
GUILD, CHANNEL, MESSAGE, USER = "123456789012345678", "223456789012345678", "323456789012345678", "423456789012345678"
UUID = "11111111-1111-4111-8111-111111111111"


async def exercise(handler, operation):
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = DiscordClient(TOKEN, client=http)
        try:
            return await operation(client)
        finally:
            await client.aclose()
            assert not http.is_closed


def event(kind="MESSAGE_CREATE", **changes):
    data = {"id": MESSAGE, "guild_id": GUILD, "channel_id": CHANNEL,
            "author": {"id": USER, "bot": False}, "content": "Tôi làm docs",
            "timestamp": "2026-11-29T15:00:00Z"}
    data.update(changes)
    return {"op": 0, "t": kind, "s": 12, "d": data}


def test_bot_verify_channel_and_send_contract():
    calls = []
    def handler(request):
        assert request.url.host == "discord.com" and request.url.scheme == "https"
        assert request.headers["Authorization"] == "Bot " + TOKEN
        calls.append(request)
        if request.url.path.endswith("/@me"):
            return httpx.Response(200, json={"id": USER, "bot": True})
        if request.method == "GET":
            return httpx.Response(200, json={"id": CHANNEL, "guild_id": GUILD})
        body = json.loads(request.content)
        assert body["allowed_mentions"] == {"parse": [], "replied_user": False}
        assert body["nonce"] == "stable-operation" and body["enforce_nonce"] is True
        assert body["content"] == "@everyone literal"
        return httpx.Response(200, json={"id": MESSAGE, "channel_id": CHANNEL})
    async def check(client):
        assert (await client.verify())["bot"]
        await client.get_channel(CHANNEL, guild_id=GUILD)
        await client.send_message(CHANNEL, "@everyone literal", nonce="stable-operation", components=buttons(UUID, 2))
    asyncio.run(exercise(handler, check))
    assert len(calls) == 3


def test_nonbot_identity_and_wrong_guild_rejected():
    with pytest.raises(DiscordError, match="BOT_REQUIRED"):
        asyncio.run(exercise(lambda r: httpx.Response(200, json={"id": USER}), lambda c: c.verify()))
    with pytest.raises(DiscordError, match="GUILD_CHANNEL_MISMATCH"):
        asyncio.run(exercise(lambda r: httpx.Response(200, json={"id": CHANNEL, "guild_id": USER}),
                             lambda c: c.get_channel(CHANNEL, guild_id=GUILD)))


def test_validation_and_separate_button_namespaces():
    proposal = buttons(UUID, 3)[0]["components"]
    task = buttons(UUID, 4, proposal=False)[0]["components"]
    assert [b["custom_id"] for b in proposal] == [f"{a}:{UUID}:3" for a in "ar"]
    assert [b["custom_id"] for b in task] == [f"{a}:{UUID}:4" for a in "vu"]
    assert all(len(b["custom_id"]) <= 100 for b in proposal + task)
    def handler(request):
        pytest.fail("invalid input reached HTTP")
    async def check(client):
        for channel, text, kwargs in [("../users", "x", {}), (CHANNEL, "x" * 2001, {}),
                                       (CHANNEL, "x", {"nonce": "x" * 26}),
                                       (CHANNEL, "x", {"components": [{"type": 1, "components": [{"url": "https://evil.invalid"}]}]})]:
            with pytest.raises(ValueError):
                await client.send_message(channel, text, **kwargs)
    asyncio.run(exercise(handler, check))


def test_rate_limit_fractional_delay_no_retry_or_secrets():
    calls = []
    def handler(request):
        calls.append(1)
        return httpx.Response(429, json={"retry_after": 1.25, "message": TOKEN})
    with pytest.raises(DiscordRateLimited) as caught:
        asyncio.run(exercise(handler, lambda c: c.send_message(CHANNEL, "x")))
    assert caught.value.retry_after == 1.25 and TOKEN not in str(caught.value)
    assert len(calls) == 1


def test_unknown_send_outcome_no_blind_retry():
    calls = []
    def handler(request):
        calls.append(1)
        raise httpx.ReadTimeout(TOKEN, request=request)
    with pytest.raises(DiscordSendUncertain) as caught:
        asyncio.run(exercise(handler, lambda c: c.send_message(CHANNEL, "x")))
    assert TOKEN not in str(caught.value) and caught.value.__cause__ is None and len(calls) == 1


def test_response_stream_bound_and_redirect_fail_closed():
    with pytest.raises(DiscordError, match="RESPONSE_TOO_LARGE"):
        asyncio.run(exercise(lambda r: httpx.Response(200, content=b"x" * (1024 * 1024 + 1)), lambda c: c.verify()))
    with pytest.raises(DiscordError, match="HTTP_302"):
        asyncio.run(exercise(lambda r: httpx.Response(302, json={}, headers={"Location": "https://evil.invalid"}), lambda c: c.verify()))


def test_create_and_edit_normalization_stable_identity():
    first = normalize_gateway_event(event())
    again = event()
    again["s"] = 99
    assert normalize_gateway_event(again)["event_id"] == first["event_id"]
    assert first["source_object_id"] == f"{CHANNEL}:{MESSAGE}" and first["user_id"] == USER
    edit = normalize_gateway_event(event("MESSAGE_UPDATE", edited_timestamp="2026-11-29T15:01:00Z", content="Đổi hạn"))
    assert edit["kind"] == "message_changed" and edit["revision"] != first["revision"]


def test_partial_edit_does_not_invent_author_history_or_event_time():
    result = normalize_gateway_event({"t": "MESSAGE_UPDATE", "d": {
        "id": MESSAGE, "guild_id": GUILD, "channel_id": CHANNEL}})
    assert result["kind"] == "message_partial" and result["text"] is None
    assert result["occurred_at"] is None and result["user_id"] is None
    assert result["metadata"]["requires_read"] is True


def test_deletion_tombstone_does_not_fabricate_deletion_timestamp():
    result = normalize_gateway_event({"t": "MESSAGE_DELETE", "d": {
        "id": MESSAGE, "guild_id": GUILD, "channel_id": CHANNEL}})
    assert result["kind"] == "message_deleted" and result["text"] == ""
    assert result["occurred_at"] is None and result["metadata"]["source_removed"] is True


def test_bot_webhook_dm_ignored_and_forwarded_ownership_uncertain():
    assert normalize_gateway_event(event(author={"id": USER, "bot": True})) is None
    assert normalize_gateway_event(event(webhook_id=USER)) is None
    assert normalize_gateway_event(event(guild_id=None)) is None
    result = normalize_gateway_event(event(message_reference={"type": 1, "message_id": MESSAGE}))
    assert result["metadata"]["forwarded"] and result["metadata"]["ownership_uncertain"]
    assert result["thread_id"] is None  # reply alone is NOT thread channel metadata
    unavailable = normalize_gateway_event(event(content=""))
    assert unavailable["metadata"]["content_unavailable"] is True
