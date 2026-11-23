"""Bounded isolated local image/OCR adapters; no external OCR or URL fetch."""

import asyncio
import json
import os
import shutil
import sys
from pathlib import Path

from fastapi import HTTPException, UploadFile

from app.services.qr import parse_payload

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 12_000_000
WORKER = Path(__file__).with_name("image_worker.py")


async def read_upload(upload: UploadFile) -> bytes:
    try:
        if upload.content_type and upload.content_type not in {
            "image/png",
            "image/jpeg",
            "image/webp",
        }:
            raise HTTPException(415, "INVALID_IMAGE_TYPE")
        data = await upload.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(413, "FILE_TOO_LARGE")
        return data
    finally:
        await upload.close()


async def communicate_bounded(process, data: bytes, timeout: float, max_output: int) -> bytes:
    """Bounded output capture with cancellation-safe kill/reap for every child."""

    async def write():
        try:
            process.stdin.write(data)
            await process.stdin.drain()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            process.stdin.close()

    async def read():
        chunks = bytearray()
        while True:
            chunk = await process.stdout.read(65536)
            if not chunk:
                return bytes(chunks)
            chunks.extend(chunk)
            if len(chunks) > max_output:
                raise ValueError("OUTPUT_LIMIT")

    try:
        async with asyncio.timeout(timeout):
            _, output = await asyncio.gather(write(), read())
            await process.wait()
            return output
    finally:
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
        await process.wait()


async def image_worker(data: bytes, mode: str) -> bytes:
    # Minimal environment deliberately omits LLM/API credentials and private runtime config.
    env = {"PATH": os.defpath, "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"}
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        str(WORKER),
        mode,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env=env,
    )
    try:
        output = await communicate_bounded(
            process, data, timeout=10, max_output=40 * 1024 * 1024 if mode == "sanitize" else 65536
        )
    except (TimeoutError, ValueError):
        raise HTTPException(422, "IMAGE_PROCESSING_LIMIT") from None
    if process.returncode:
        status = {13: 413, 15: 415, 22: 422}.get(process.returncode, 422)
        raise HTTPException(status, "INVALID_IMAGE" if status == 415 else "IMAGE_PROCESSING_LIMIT")
    return output


async def read_image(upload: UploadFile) -> bytes:
    """Return sanitized PNG bytes, not a live native decoder in the server process."""
    return await image_worker(await read_upload(upload), "sanitize")


async def run_ocr(image: bytes) -> str | None:
    binary = shutil.which("tesseract")
    if not binary:
        return None
    process = await asyncio.create_subprocess_exec(
        binary,
        "stdin",
        "stdout",
        "-l",
        "vie+eng",
        "--psm",
        "6",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env={"PATH": os.defpath, "LANG": "C.UTF-8", "OMP_THREAD_LIMIT": "1"},
    )
    try:
        output = await communicate_bounded(process, image, timeout=6, max_output=80000)
        if process.returncode != 0:
            return None
        return output.decode("utf-8", errors="replace").strip()[:20000] or None
    except (TimeoutError, ValueError):
        return None


async def extract_ocr(files: list[UploadFile]) -> dict:
    if not 1 <= len(files) <= 5:
        for upload in files:
            await upload.close()
        raise HTTPException(422, "FILE_COUNT_LIMIT")
    items = []
    try:
        for index, upload in enumerate(files, 1):
            image = await read_image(upload)
            text = await run_ocr(image)
            items.append(
                {
                    "source_id": f"s{index}",
                    "filename": f"Ảnh {index}",
                    "text": text or "",
                    "status": "OK" if text else "MANUAL_REQUIRED",
                    "message": "Hãy kiểm tra và sửa văn bản trước khi phân tích; nhận diện người nói có thể không chính xác."
                    if text
                    else "Chưa trích được văn bản bằng OCR cục bộ. Hãy nhập hoặc dán nội dung ảnh thủ công; không có nội dung nào được bịa ra.",
                }
            )
    finally:
        for upload in files:
            await upload.close()
    text = "\n".join(item["text"] for item in items)
    if len(text) > 20000:
        text = text[:20000]
        for item in items:
            item["message"] += " Tổng văn bản được giới hạn 20.000 ký tự."
    return {"items": items, "text": text}


async def decode_qr(upload: UploadFile) -> dict:
    output = await image_worker(await read_upload(upload), "qr")
    return parse_payload(json.loads(output)["payload"])
