"""Offline Telegram HTTP contracts; synthetic token, no account/API writes.

Official reference: https://core.telegram.org/bots/api
"""
import asyncio
import json

import httpx
import pytest

from followthrough_connectors.telegram import (
    TelegramClient, TelegramError, TelegramRateLimited, TelegramSendUncertain,
    parse_update, proposal_keyboard, task_keyboard,
)

TOKEN = "123456:synthetic_test_token"
UUID = "11111111-1111-4111-8111-111111111111"


def run(coro):
    return asyncio.run(coro)


async def exercise(handler, operation):
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as transport:
        client = TelegramClient(TOKEN, client=transport)
        try:
            return await operation(client)
        finally:
            await client.aclose()
            assert not transport.is_closed  # caller owns injected client


def message(**changes):
    result = {"message_id": 42, "date": 1795755600, "chat": {"id": -100123, "type": "supergroup"},
              "from": {"id": 7, "is_bot": False}, "text": "Tôi làm docs"}
    result.update(changes)
    return result


def test_method_payloads_poll_offset_and_plain_keyboard():
    requests = []
    def handler(request):
        assert request.url.scheme == "https" and request.url.host == "api.telegram.org"
        assert request.method == "POST"
        requests.append((request.url.path.rsplit("/", 1)[-1], json.loads(request.content)))
        return httpx.Response(200, json={"ok": True, "result": []})
    async def check(client):
        await client.get_me()
        await client.get_updates(offset=101, timeout=20)
        await client.send_message(-100123, "<b>literal</b>", proposal_keyboard(UUID, 3), 42)
        await client.answer_callback_query("callback-1", "Đã nhận")
    run(exercise(handler, check))
    assert [item[0] for item in requests] == ["getMe", "getUpdates", "sendMessage", "answerCallbackQuery"]
    poll = requests[1][1]
    assert poll["offset"] == 101 and poll["timeout"] == 20
    assert poll["allowed_updates"] == ["message", "edited_message", "callback_query"]
    sent = requests[2][1]
    assert "parse_mode" not in sent and sent["reply_parameters"] == {"message_id": 42}
    buttons = [b for row in sent["reply_markup"]["inline_keyboard"] for b in row]
    assert [b["callback_data"] for b in buttons] == [f"{a}:{UUID}:3" for a in "ar"]
    task_id = "22222222-2222-4222-8222-222222222222"
    task_buttons = task_keyboard(task_id, 4)["inline_keyboard"][0]
    assert [b["callback_data"] for b in task_buttons] == [f"{a}:{task_id}:4" for a in "vu"]
    assert all(len(b["callback_data"].encode()) <= 64 for b in buttons + task_buttons)


def test_local_validation_never_calls_transport():
    def handler(request):
        pytest.fail("invalid request reached transport")
    async def check(client):
        for args in [(None, 21), (-1, 20), (0, True)]:
            with pytest.raises(ValueError):
                await client.get_updates(*args)
        with pytest.raises(ValueError):
            await client.send_message(1, "x", {"inline_keyboard": [[{"text": "x", "callback_data": "ă" * 33}]]})
        with pytest.raises(ValueError):
            await client.download_voice("file", max_bytes=15 * 1024 * 1024 + 1)
    run(exercise(handler, check))
    with pytest.raises(ValueError, match="CALLBACK_TOO_LONG"):
        proposal_keyboard(UUID, 10 ** 30)
    with pytest.raises(ValueError, match="SETUP_REQUIRED"):
        TelegramClient("https://untrusted.invalid/token")


@pytest.mark.parametrize("parameters,expected", [({"retry_after": 37}, 37), (None, 60), ({"retry_after": True}, 60)])
def test_rate_limit_no_autoretry_no_token_leak(parameters, expected):
    calls = []
    def handler(request):
        calls.append(1)
        return httpx.Response(429, json={"ok": False, "error_code": 429,
            "description": TOKEN, "parameters": parameters})
    with pytest.raises(TelegramRateLimited) as caught:
        run(exercise(handler, lambda client: client.send_message(1, "hello")))
    assert caught.value.retry_after == expected and TOKEN not in str(caught.value)
    assert len(calls) == 1


@pytest.mark.parametrize("failure", ["timeout", "500", "invalid-json"])
def test_send_unknown_outcome_never_retry(failure):
    calls = []
    def handler(request):
        calls.append(1)
        if failure == "timeout":
            raise httpx.ReadTimeout(TOKEN, request=request)
        if failure == "500":
            return httpx.Response(500, json={"ok": False, "description": TOKEN})
        return httpx.Response(200, content=TOKEN.encode())
    with pytest.raises(TelegramSendUncertain) as caught:
        run(exercise(handler, lambda client: client.send_message(1, "hello")))
    assert TOKEN not in str(caught.value) and caught.value.__cause__ is None
    assert len(calls) == 1


def test_download_voice_fixed_host_and_stream_limit():
    calls = []
    def handler(request):
        calls.append(request)
        if request.method == "POST":
            return httpx.Response(200, json={"ok": True, "result": {"file_path": "voice/file_42.oga", "file_size": 4}})
        assert request.url.host == "api.telegram.org"
        assert request.url.path == f"/file/bot{TOKEN}/voice/file_42.oga"
        return httpx.Response(200, content=b"OggS")
    assert run(exercise(handler, lambda client: client.download_voice("file-id"))) == b"OggS"
    assert len(calls) == 2
    def overflow(request):
        if request.method == "POST":
            return httpx.Response(200, json={"ok": True, "result": {"file_path": "voice/file.oga"}})
        return httpx.Response(200, content=b"x" * 11)
    with pytest.raises(TelegramError, match="VOICE_TOO_LARGE"):
        run(exercise(overflow, lambda client: client.download_voice("file-id", max_bytes=10)))


@pytest.mark.parametrize("path", ["../secret", "voice/../secret", "https://evil.invalid/a", "/voice/a", "voice/%2e%2e/a", "voice/a?token=x", "voice/a#x"])
def test_unsafe_provider_file_path_never_downloaded(path):
    calls = []
    def handler(request):
        calls.append(request.method)
        return httpx.Response(200, json={"ok": True, "result": {"file_path": path}})
    with pytest.raises(TelegramError, match="INVALID_FILE_PATH"):
        run(exercise(handler, lambda client: client.download_voice("file-id")))
    assert calls == ["POST"]


def test_declared_voice_size_blocks_download_and_redirect_not_followed():
    calls = []
    def large(request):
        calls.append(1)
        return httpx.Response(200, json={"ok": True, "result": {"file_path": "voice/a.oga", "file_size": 2 * 1024 * 1024 + 1}})
    with pytest.raises(TelegramError, match="VOICE_TOO_LARGE"):
        run(exercise(large, lambda client: client.download_voice("file-id")))
    assert len(calls) == 1
    def redirect(request):
        calls.append(1)
        return httpx.Response(302, headers={"Location": "https://evil.invalid/"}, json={"ok": False})
    with pytest.raises(TelegramError):
        run(exercise(redirect, lambda client: client.get_me()))
    assert len(calls) == 2


def test_parse_text_edit_reply_and_forwarded_uncertainty():
    raw = message(reply_to_message={"message_id": 41}, forward_origin={"type": "hidden_user"})
    result = parse_update({"update_id": 100, "message": raw})
    assert result["kind"] == "text" and result["chat_id"] == -100123
    assert result["user_id"] == 7 and result["message_id"] == 42
    assert result["reply_to_message_id"] == 41 and result["metadata"]["ownership_uncertain"] is True
    edited = parse_update({"update_id": 101, "edited_message": message(edit_date=1795755660, text="Dời docs")})
    assert edited["edited"] is True and edited["text"] == "Dời docs"
    assert edited["occurred_at"] != result["occurred_at"]


def test_parse_voice_and_callback_actor_not_bot_message_author():
    voice = {"file_id": "voice-file-id", "duration": 4, "mime_type": "audio/ogg", "file_size": 100}
    result = parse_update({"update_id": 102, "message": message(text="", voice=voice)})
    assert result["kind"] == "voice" and result["voice"] == voice
    callback = {"id": "callback-1", "from": {"id": 9, "is_bot": False},
                "data": f"a:{UUID}:3", "message": message(**{"from": {"id": 1, "is_bot": True}})}
    result = parse_update({"update_id": 103, "callback_query": callback})
    assert result["kind"] == "callback" and result["user_id"] == 9
    assert result["callback_query_id"] == "callback-1" and result["callback_data"] == f"a:{UUID}:3"
    assert result["text"] == "" and result["metadata"]["source_author_id"] == 1


@pytest.mark.parametrize("update", [None, {}, {"update_id": True}, {"update_id": 1, "callback_query": []},
    {"update_id": 1, "message": message(**{"from": {"id": 1, "is_bot": True}})},
    {"update_id": 1, "message": message(date=True)}, {"update_id": 1, "message": message(chat=None)}])
def test_invalid_and_bot_updates_ignored(update):
    assert parse_update(update) is None
