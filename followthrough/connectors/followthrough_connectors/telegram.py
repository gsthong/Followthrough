"""Official Telegram Bot API HTTP adapter; no personal account scraping.

Evidence: https://core.telegram.org/bots/api (getUpdates, sendMessage,
answerCallbackQuery, getFile, InlineKeyboardButton). Bot tokens necessarily occur
in provider URL paths: disable HTTP wire/access logging, never log request objects.
Caller owns enrollment, chat/user authorization, durable offsets and action policy.
"""

from datetime import datetime, timezone
import json
import os
import re
from uuid import UUID

import httpx


class TelegramError(Exception):
    """Sanitized public error; no provider body, request URL or credentials."""


class TelegramSendUncertain(TelegramError):
    pass


class TelegramRateLimited(TelegramError):
    def __init__(self, retry_after=60):
        self.retry_after = retry_after
        super().__init__("TELEGRAM_RATE_LIMITED")


def _integer(value, code="TELEGRAM_INVALID_ID"):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(code)
    return value


def _keyboard(object_id, version, actions):
    canonical_id = str(UUID(str(object_id)))
    _integer(version)
    if version < 0:
        raise ValueError("TELEGRAM_INVALID_VERSION")
    buttons = []
    for action, label in actions:
        data = f"{action}:{canonical_id}:{version}"
        if len(data.encode("utf-8")) > 64:
            raise ValueError("TELEGRAM_CALLBACK_TOO_LONG")
        buttons.append({"text": label, "callback_data": data})
    return {"inline_keyboard": [buttons]}


def proposal_keyboard(proposal_id, version):
    return _keyboard(proposal_id, version, (("a", "Chấp nhận"), ("r", "Từ chối")))


def task_keyboard(task_id, version):
    return _keyboard(task_id, version, (("v", "Xem"), ("u", "Hoàn tác")))


class TelegramClient:
    def __init__(self, token=None, *, client=None):
        self._token = token if token is not None else os.environ.get("TELEGRAM_BOT_TOKEN", "")
        if not isinstance(self._token, str) or not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", self._token):
            raise ValueError("TELEGRAM_SETUP_REQUIRED")
        self._owned_client = client is None
        self._client = client or httpx.AsyncClient(trust_env=False, follow_redirects=False)

    async def aclose(self):
        if self._owned_client:
            await self._client.aclose()

    async def _call(self, method, payload, *, timeout=10, uncertain=False):
        try:
            async with self._client.stream("POST", f"https://api.telegram.org/bot{self._token}/{method}",
                    json=payload, timeout=timeout, follow_redirects=False) as response:
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > 2 * 1024 * 1024:
                        if uncertain:
                            raise TelegramSendUncertain("TELEGRAM_SEND_OUTCOME_UNKNOWN")
                        raise TelegramError("TELEGRAM_RESPONSE_TOO_LARGE")
            try:
                data = json.loads(body)
                if not isinstance(data, dict):
                    raise ValueError()
            except ValueError:
                if uncertain:
                    raise TelegramSendUncertain("TELEGRAM_SEND_OUTCOME_UNKNOWN") from None
                raise TelegramError("TELEGRAM_INVALID_RESPONSE") from None
            if response.status_code == 429 or data.get("error_code") == 429:
                parameters = data.get("parameters")
                delay = parameters.get("retry_after", 60) if isinstance(parameters, dict) else 60
                if isinstance(delay, bool) or not isinstance(delay, int) or delay < 1:
                    delay = 60
                raise TelegramRateLimited(delay)
            if response.status_code >= 500 and uncertain:
                raise TelegramSendUncertain("TELEGRAM_SEND_OUTCOME_UNKNOWN")
            if response.status_code != 200 or data.get("ok") is not True or "result" not in data:
                raise TelegramError("TELEGRAM_REQUEST_REJECTED")
            return data["result"]
        except httpx.HTTPError:
            if uncertain:
                raise TelegramSendUncertain("TELEGRAM_SEND_OUTCOME_UNKNOWN") from None
            raise TelegramError("TELEGRAM_UNAVAILABLE") from None

    async def get_me(self):
        return await self._call("getMe", {})

    async def get_updates(self, offset=None, timeout=20):
        _integer(timeout, "TELEGRAM_INVALID_TIMEOUT")
        if not 0 <= timeout <= 20:
            raise ValueError("TELEGRAM_INVALID_TIMEOUT")
        payload = {"timeout": timeout, "limit": 100,
                   "allowed_updates": ["message", "edited_message", "callback_query"]}
        if offset is not None:
            _integer(offset)
            if offset < 0:
                raise ValueError("TELEGRAM_INVALID_OFFSET")
            payload["offset"] = offset
        return await self._call("getUpdates", payload, timeout=timeout + 5)

    async def send_message(self, chat_id, text, reply_markup=None, reply_to_message_id=None):
        _integer(chat_id)
        if not isinstance(text, str) or not 1 <= len(text) <= 4096:
            raise ValueError("TELEGRAM_INVALID_TEXT")
        payload = {"chat_id": chat_id, "text": text, "link_preview_options": {"is_disabled": True}}
        if reply_markup is not None:
            if not isinstance(reply_markup, dict) or not isinstance(reply_markup.get("inline_keyboard"), list):
                raise ValueError("TELEGRAM_INVALID_KEYBOARD")
            rows = reply_markup["inline_keyboard"]
            if len(rows) > 10:
                raise ValueError("TELEGRAM_INVALID_KEYBOARD")
            for row in rows:
                if not isinstance(row, list) or len(row) > 8:
                    raise ValueError("TELEGRAM_INVALID_KEYBOARD")
                for button in row:
                    if (not isinstance(button, dict) or set(button) != {"text", "callback_data"}
                            or not isinstance(button["text"], str) or not 1 <= len(button["text"]) <= 64
                            or not isinstance(button["callback_data"], str)
                            or not 1 <= len(button["callback_data"].encode()) <= 64):
                        raise ValueError("TELEGRAM_INVALID_KEYBOARD")
            payload["reply_markup"] = reply_markup
        if reply_to_message_id is not None:
            payload["reply_parameters"] = {"message_id": _integer(reply_to_message_id)}
        return await self._call("sendMessage", payload, uncertain=True)

    async def answer_callback_query(self, callback_query_id, text=None):
        if not isinstance(callback_query_id, str) or not 1 <= len(callback_query_id) <= 256:
            raise ValueError("TELEGRAM_INVALID_CALLBACK")
        payload = {"callback_query_id": callback_query_id}
        if text is not None:
            if not isinstance(text, str) or len(text) > 200:
                raise ValueError("TELEGRAM_INVALID_CALLBACK_TEXT")
            payload["text"] = text
        return await self._call("answerCallbackQuery", payload, uncertain=True)

    async def get_file(self, file_id):
        if not isinstance(file_id, str) or not 1 <= len(file_id) <= 512:
            raise ValueError("TELEGRAM_INVALID_FILE_ID")
        return await self._call("getFile", {"file_id": file_id})

    async def download_voice(self, file_id, *, max_bytes=2 * 1024 * 1024):
        _integer(max_bytes, "TELEGRAM_INVALID_DOWNLOAD_LIMIT")
        if not 1 <= max_bytes <= 15 * 1024 * 1024:
            raise ValueError("TELEGRAM_INVALID_DOWNLOAD_LIMIT")
        info = await self.get_file(file_id)
        if not isinstance(info, dict):
            raise TelegramError("TELEGRAM_INVALID_FILE")
        path = info.get("file_path")
        size = info.get("file_size")
        if size is not None and (isinstance(size, bool) or not isinstance(size, int) or size < 0 or size > max_bytes):
            raise TelegramError("TELEGRAM_VOICE_TOO_LARGE")
        # No absolute path, URL, percent escape, dot segment, query or token injection.
        if (not isinstance(path, str) or len(path) > 512
                or not re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_.-]+)+", path)
                or any(part in {".", ".."} or ".." in part for part in path.split("/"))):
            raise TelegramError("TELEGRAM_INVALID_FILE_PATH")
        try:
            async with self._client.stream("GET", f"https://api.telegram.org/file/bot{self._token}/{path}",
                    timeout=20, follow_redirects=False) as response:
                if response.status_code == 429:
                    try:
                        delay = max(1, int(response.headers.get("Retry-After", "60")))
                    except ValueError:
                        delay = 60
                    raise TelegramRateLimited(delay)
                if response.status_code != 200:
                    raise TelegramError("TELEGRAM_DOWNLOAD_FAILED")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > max_bytes:
                        raise TelegramError("TELEGRAM_VOICE_TOO_LARGE")
                return bytes(body)
        except httpx.HTTPError:
            raise TelegramError("TELEGRAM_DOWNLOAD_FAILED") from None


def parse_update(update):
    """Normalize authorized Bot API payload data; does NOT authorize chat/user actions."""
    if not isinstance(update, dict) or isinstance(update.get("update_id"), bool) or not isinstance(update.get("update_id"), int):
        return None
    callback = update.get("callback_query")
    if callback is not None and not isinstance(callback, dict):
        return None
    edited = "edited_message" in update
    message = callback.get("message") if isinstance(callback, dict) else update.get("edited_message", update.get("message"))
    if not isinstance(message, dict):
        return None
    user = callback.get("from") if isinstance(callback, dict) else message.get("from")
    chat = message.get("chat", {})
    if not isinstance(user, dict) or user.get("is_bot") or not isinstance(chat, dict):
        return None
    for value in (user.get("id"), chat.get("id"), message.get("message_id")):
        if isinstance(value, bool) or not isinstance(value, int):
            return None
    stamp = message.get("edit_date", message.get("date")) if edited else message.get("date")
    try:
        if isinstance(stamp, bool) or not isinstance(stamp, int):
            return None
        occurred = datetime.fromtimestamp(stamp, timezone.utc).isoformat()
    except (ValueError, OverflowError, OSError):
        return None
    voice = message.get("voice")
    text = message.get("text", message.get("caption", ""))
    kind = "callback" if callback else "voice" if isinstance(voice, dict) else "text"
    if not isinstance(text, str) or len(text) > 20000:
        return None
    if kind == "text" and not text:
        return None
    if kind == "voice" and (not isinstance(voice.get("file_id"), str) or len(voice["file_id"]) > 512):
        return None
    if callback and (not isinstance(callback.get("data"), str) or not 1 <= len(callback["data"].encode()) <= 64
                     or not isinstance(callback.get("id"), str)):
        return None
    reply = message.get("reply_to_message", {})
    forwarded = bool(message.get("forward_origin") or message.get("forward_date") or message.get("forward_from"))
    return {"kind": kind, "update_id": update["update_id"], "chat_id": chat["id"], "user_id": user["id"],
            "message_id": message["message_id"], "occurred_at": occurred, "edited": edited,
            "reply_to_message_id": reply.get("message_id") if isinstance(reply, dict) else None,
            "text": text if kind != "callback" else "", "voice": voice if kind == "voice" else None,
            "callback_query_id": callback.get("id") if callback else None,
            "callback_data": callback.get("data") if callback else None,
            "metadata": {"forwarded": forwarded, "ownership_uncertain": forwarded or bool(message.get("sender_chat")),
                         "chat_type": chat.get("type"), "source_author_id": message["from"].get("id") if isinstance(message.get("from"), dict) else None}}
