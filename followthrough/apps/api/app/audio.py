"""Explicit-consent audio-to-editable-text adapter. No implicit ingestion or speaker claims."""

import asyncio
import json
import os
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.datastructures import UploadFile

from app.auth import current
from app.db import Project, get_db
from app.workflow import scoped

router = APIRouter()
MAX_AUDIO_BYTES = 15 * 1024 * 1024


@dataclass(frozen=True, repr=False)
class ASRConfig:
    base_url: str
    api_key: str
    model: str

    @classmethod
    def from_environment(cls):
        # ASR authorization is independent of LLM config. No credential discovery or .env reading.
        return cls(
            os.getenv("ASR_BASE_URL", ""), os.getenv("ASR_API_KEY", ""), os.getenv("ASR_MODEL", "")
        )

    def validate(self):
        if not self.base_url or not self.api_key or not self.model:
            raise HTTPException(503, "ASR_SETUP_REQUIRED")
        try:
            parsed = urlsplit(self.base_url)
        except ValueError:
            raise HTTPException(503, "ASR_CONFIGURATION_INVALID") from None
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise HTTPException(503, "ASR_CONFIGURATION_INVALID")


@router.get("/v1/audio/status")
def audio_status(context=Depends(current)):
    config = ASRConfig.from_environment()
    try:
        config.validate()
        configured = True
    except HTTPException:
        configured = False
    return {
        "configured": configured,
        "max_bytes": MAX_AUDIO_BYTES,
        "model_status": "LIVE_CONFIGURED" if configured else "UNAVAILABLE",
    }


class AudioTranscript(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=20000)
    language: str | None = Field(default=None, max_length=40)
    model_status: str = "LIVE_ASR"
    ingested: bool = False


def audio_type(data: bytes):
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "audio.wav", "audio/wav"
    if len(data) >= 10 and data[:3] == b"ID3" and all(byte < 128 for byte in data[6:10]):
        return "audio.mp3", "audio/mpeg"
    if (
        len(data) >= 4
        and data[0] == 0xFF
        and data[1] & 0xE0 == 0xE0
        and (data[1] >> 1) & 3
        and data[2] >> 4 not in {0, 15}
        and (data[2] >> 2) & 3 != 3
    ):
        return "audio.mp3", "audio/mpeg"
    if (
        len(data) >= 16
        and data[4:8] == b"ftyp"
        and data[8:12] in {b"M4A ", b"M4B ", b"isom", b"mp42", b"mp41"}
    ):
        return "audio.m4a", "audio/mp4"
    if data.startswith(b"OggS") and b"OpusHead" in data[:4096]:
        return "voice.ogg", "audio/ogg"
    if data.startswith(b"\x1a\x45\xdf\xa3") and b"webm" in data[:4096].lower():
        return "audio.webm", "audio/webm"
    raise HTTPException(415, "UNSUPPORTED_AUDIO_CONTENT")


async def transcribe_audio(data: bytes, config: ASRConfig, *, transport=None):
    config.validate()
    if not data or len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413 if len(data) > MAX_AUDIO_BYTES else 422, "AUDIO_SIZE_LIMIT")
    filename, mime = audio_type(data)
    try:
        async with asyncio.timeout(90):
            async with httpx.AsyncClient(
                trust_env=False, follow_redirects=False, timeout=90, transport=transport
            ) as client:
                async with client.stream(
                    "POST",
                    config.base_url.rstrip("/") + "/audio/transcriptions",
                    headers={"Authorization": "Bearer " + config.api_key},
                    files={"file": (filename, data, mime)},
                    data={"model": config.model, "response_format": "json"},
                ) as response:
                    response.raise_for_status()
                    output = bytearray()
                    async for chunk in response.aiter_bytes():
                        output.extend(chunk)
                        if len(output) > 1024 * 1024:
                            raise HTTPException(503, "ASR_OUTPUT_LIMIT")
                payload = json.loads(output)
                text = payload.get("text")
                language = payload.get("language")
                if (
                    not isinstance(text, str)
                    or not text.strip()
                    or len(text) > 20000
                    or (language is not None and not isinstance(language, str))
                ):
                    raise ValueError()
                return AudioTranscript(text=text.strip(), language=language)
    except (TimeoutError, httpx.TimeoutException):
        raise HTTPException(504, "ASR_TIMEOUT") from None
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        raise HTTPException(503, "ASR_RESPONSE_INVALID") from None


@router.post("/v1/meetings/audio", response_model=AudioTranscript)
async def upload_audio(request: Request, context=Depends(current), db=Depends(get_db)):
    # Multipart is bounded globally by API guard; parser limits prevent file-count/field abuse.
    async with request.form(max_files=1, max_fields=3, max_part_size=1024) as form:
        if form.get("recording_consent") != "true" or form.get("processing_consent") != "true":
            raise HTTPException(403, "AUDIO_CONSENT_REQUIRED")
        project_id = form.get("project_id")
        if not isinstance(project_id, str):
            raise HTTPException(422, "PROJECT_REQUIRED")
        scoped(db, Project, project_id, context["workspace"].id)
        config = ASRConfig.from_environment()
        config.validate()
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise HTTPException(422, "AUDIO_FILE_REQUIRED")
        if upload.content_type not in {
            "audio/wav",
            "audio/x-wav",
            "audio/mpeg",
            "audio/mp3",
            "audio/mp4",
            "audio/x-m4a",
            "video/mp4",
            "audio/webm",
            "audio/ogg",
            "video/webm",
            "application/octet-stream",
        }:
            raise HTTPException(415, "UNSUPPORTED_AUDIO_TYPE")
        try:
            data = await upload.read(MAX_AUDIO_BYTES + 1)
            return await transcribe_audio(data, config)
        finally:
            await upload.close()
