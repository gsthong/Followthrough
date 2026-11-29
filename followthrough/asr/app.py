"""Loopback CPU ASR. OpenAI-compatible transcript response; no speaker inference."""

import asyncio
import json
import os
import secrets
import sys
import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartParser

MAX_BYTES = 15 * 1024 * 1024
ROOT = Path(__file__).resolve().parent
MultiPartParser.spool_max_size = 16 * 1024 * 1024
app = FastAPI(title="FOLLOWTHROUGH local CPU ASR", docs_url=None, redoc_url=None)
active = False


class BodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        count = 0

        async def bounded():
            nonlocal count
            message = await receive()
            count += len(message.get("body", b""))
            if count > 16 * 1024 * 1024:
                raise HTTPException(413, "AUDIO_SIZE_LIMIT")
            return message

        async def private(message):
            if message["type"] == "http.response.start":
                message["headers"] += [
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                ]
            await send(message)

        await self.app(scope, bounded, private)


app.add_middleware(BodyLimit)


@app.exception_handler(Exception)
async def safe_failure(request, exc):
    return JSONResponse({"detail": "ASR_PROCESSING_FAILED"}, status_code=503)


@app.get("/health")
def health():
    return {"status": "ok", "engine": "faster-whisper", "device": "cpu", "compute_type": "int8"}


def authorized(request):
    expected = os.getenv("LOCAL_ASR_API_KEY", "")
    if not expected:
        raise HTTPException(503, "LOCAL_ASR_TOKEN_REQUIRED")
    supplied = request.headers.get("authorization", "")
    if not secrets.compare_digest(supplied, "Bearer " + expected):
        raise HTTPException(401, "UNAUTHORIZED")


async def run_worker(data: bytes, language: str | None):
    with tempfile.TemporaryDirectory(prefix="followthrough-asr-") as directory:
        path = Path(directory) / "audio.bin"
        path.write_bytes(data)
        # No inherited API/LLM credentials or proxy variables enter native decoder/model process.
        env = {
            "PATH": os.defpath,
            "LANG": "C.UTF-8",
            "OMP_NUM_THREADS": "2",
            "OPENBLAS_NUM_THREADS": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "HF_HUB_OFFLINE": "1",
        }
        model = os.getenv("LOCAL_ASR_MODEL", "tiny")
        cache = str(Path(os.getenv("LOCAL_ASR_CACHE", str(ROOT / ".cache"))).resolve())
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-I",
            str(ROOT / "worker.py"),
            str(path),
            model,
            cache,
            language or "",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env=env,
        )
        try:
            async with asyncio.timeout(80):
                output = bytearray()
                while chunk := await process.stdout.read(16384):
                    output.extend(chunk)
                    if len(output) > 128 * 1024:
                        raise HTTPException(503, "ASR_OUTPUT_LIMIT")
                await process.wait()
                if process.returncode:
                    code = {
                        20: "MODEL_NOT_CACHED",
                        21: "AUDIO_DURATION_LIMIT",
                        22: "INVALID_AUDIO",
                    }.get(process.returncode, "ASR_PROCESSING_FAILED")
                    raise HTTPException(503 if process.returncode == 20 else 422, code)
                return json.loads(output)
        except TimeoutError:
            raise HTTPException(504, "ASR_TIMEOUT") from None
        finally:
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
            await process.wait()


@app.post("/v1/audio/transcriptions")
async def transcribe(request: Request):
    authorized(request)
    global active
    if active:
        raise HTTPException(429, "ASR_BUSY")
    active = True
    try:
        async with request.form(max_files=1, max_fields=3, max_part_size=1024) as form:
            configured = os.getenv("LOCAL_ASR_MODEL", "tiny")
            if form.get("model", configured) != configured:
                raise HTTPException(422, "MODEL_NOT_CONFIGURED")
            if form.get("response_format", "json") not in {"json", "verbose_json"}:
                raise HTTPException(422, "UNSUPPORTED_RESPONSE_FORMAT")
            language = form.get("language")
            if language is not None and (
                not isinstance(language, str)
                or not language.isascii()
                or not language.isalpha()
                or len(language) > 3
            ):
                raise HTTPException(422, "INVALID_LANGUAGE")
            file = form.get("file")
            if not isinstance(file, UploadFile):
                raise HTTPException(422, "AUDIO_FILE_REQUIRED")
            data = await file.read(MAX_BYTES + 1)
            if not data or len(data) > MAX_BYTES:
                raise HTTPException(413, "AUDIO_SIZE_LIMIT")
            return await run_worker(data, language)
    finally:
        active = False
