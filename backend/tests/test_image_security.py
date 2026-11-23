"""Synthetic isolated-worker/resource and framework error tests."""

import asyncio
import io
import sys

import pytest
from fastapi import UploadFile
from PIL import Image
from PIL.PngImagePlugin import PngInfo
from starlette.datastructures import Headers
from starlette.formparsers import MultiPartParser

from app.services.images import communicate_bounded, read_image


async def test_sanitized_image_has_no_original_metadata():
    image = Image.new("RGB", (32, 32), "white")
    metadata = PngInfo()
    metadata.add_text("private", "SYNTHETIC_PRIVATE_METADATA")
    buffer = io.BytesIO()
    image.save(buffer, "PNG", pnginfo=metadata)
    result = await read_image(
        UploadFile(
            filename="a.png",
            file=io.BytesIO(buffer.getvalue()),
            headers=Headers({"content-type": "image/png"}),
        )
    )
    with Image.open(io.BytesIO(result)) as clean:
        assert clean.info == {}
    assert b"SYNTHETIC_PRIVATE_METADATA" not in result


async def test_native_worker_timeout_kills_and_reaps():
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        "-c",
        "import time; time.sleep(60)",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
    )
    with pytest.raises(TimeoutError):
        await communicate_bounded(process, b"", timeout=0.02, max_output=100)
    assert process.returncode is not None


async def test_native_worker_output_limit_kills_and_reaps():
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        "-c",
        "import sys; sys.stdout.write('x'*100000); sys.stdout.flush()",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
    )
    with pytest.raises(ValueError, match="OUTPUT_LIMIT"):
        await communicate_bounded(process, b"", timeout=2, max_output=100)
    assert process.returncode is not None


async def test_native_worker_cancellation_kills_and_reaps():
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        "-c",
        "import time; time.sleep(60)",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
    )
    task = asyncio.create_task(communicate_bounded(process, b"", timeout=30, max_output=100))
    await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert process.returncode is not None


async def test_bounded_multipart_files_do_not_spool_to_disk():
    body = (
        b'--test\r\nContent-Disposition: form-data; name="file"; filename="a.png"\r\nContent-Type: image/png\r\n\r\n'
        + b"x" * (2 * 1024 * 1024)
        + b"\r\n--test--\r\n"
    )

    async def stream():
        yield body

    parser = MultiPartParser(
        Headers({"content-type": "multipart/form-data; boundary=test"}), stream(), max_files=1
    )
    form = await parser.parse()
    try:
        assert not form["file"].file._rolled
    finally:
        await form.close()
