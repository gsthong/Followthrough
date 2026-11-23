"""Direct ASGI tests for transport/concurrency bounds without real sockets."""

import asyncio
import struct
import zlib

import pytest
from fastapi import HTTPException, UploadFile

from app.config import settings
from app.main import Guard
from app.services.images import read_image


def scope(headers=None):
    return {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/analysis",
        "client": ("synthetic", 123),
        "headers": headers or [],
    }


async def test_chunked_body_without_content_length_is_bounded():
    async def downstream(scope, receive, send):
        with pytest.raises(HTTPException) as caught:
            await receive()
            await receive()
        assert caught.value.status_code == 413

    chunks = iter([b"x" * 100000, b"y" * 40000])

    async def receive():
        return {"type": "http.request", "body": next(chunks), "more_body": True}

    async def send(message):
        pass

    await Guard(downstream)(scope(), receive, send)


async def test_concurrency_rejects_excess_and_releases(monkeypatch):
    monkeypatch.setattr(settings, "max_concurrent_work", 1)
    entered, release = asyncio.Event(), asyncio.Event()

    async def downstream(scope, receive, send):
        entered.set()
        await release.wait()

    guard = Guard(downstream)

    async def receive():
        return {"type": "http.request", "body": b""}

    output = []

    async def send(message):
        output.append(message)

    first = asyncio.create_task(guard(scope(), receive, send))
    await entered.wait()
    await guard(scope(), receive, send)
    assert output[0]["status"] == 503
    release.set()
    await first
    assert guard.active == 0


async def test_global_deadline_returns_safe_timeout(monkeypatch):
    monkeypatch.setattr(settings, "request_timeout_seconds", 0.01)

    async def downstream(scope, receive, send):
        await asyncio.Event().wait()

    async def receive():
        return {"type": "http.request", "body": b""}

    messages = []

    async def send(message):
        messages.append(message)

    guard = Guard(downstream)
    await guard(scope(), receive, send)
    assert messages[0]["status"] == 504
    assert guard.active == 0
    assert b"TIMEOUT" in messages[1]["body"]


async def test_decompression_dimension_bomb_rejected():
    import io

    def chunk(kind, data):
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    data = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 10000, 10000, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", b"")
        + chunk(b"IEND", b"")
    )
    with pytest.raises(HTTPException) as caught:
        await read_image(UploadFile(filename="bomb.png", file=io.BytesIO(data)))
    assert caught.value.status_code in {413, 415}
