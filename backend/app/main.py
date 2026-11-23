"""Secure stateless FastAPI transport. Never logs raw requests or model output."""

import asyncio
import json
import logging
import shutil
import time
from collections import defaultdict, deque
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.formparsers import MultiPartParser

from app.config import settings
from app.models import AnalysisInput, AnalysisResponse, FeedbackInput, PaymentInput, TextInput
from app.services.analysis import analyze
from app.services.normalization import normalize

# All accepted upload data stays in bounded RAM; request guard caps body at26MiB.
MultiPartParser.spool_max_size = 26 * 1024 * 1024

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
app = FastAPI(title="BEFORE", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class NormalizeInput(TextInput):
    consent_to_process: bool


def error(code, message, status, request_id, retryable=False):
    return JSONResponse(
        {
            "error": {
                "code": code,
                "message": message,
                "request_id": request_id,
                "retryable": retryable,
            }
        },
        status_code=status,
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Request-ID": request_id,
        },
    )


class Guard:
    """ASGI body bound also covers missing/false Content-Length and chunked uploads."""

    def __init__(self, app):
        self.app = app
        self.active = 0
        self.requests = defaultdict(deque)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        headers = dict(scope.get("headers", []))
        path = scope.get("path", "")
        expensive = scope["method"] == "POST"
        limit = (
            26 * 1024 * 1024 if path in {"/api/v1/ocr/extract", "/api/v1/qr/decode"} else 128 * 1024
        )
        try:
            declared = int(headers.get(b"content-length", b"0"))
        except ValueError:
            declared = limit + 1
        if declared > limit or declared < 0:
            return await error(
                "REQUEST_TOO_LARGE", "Nội dung vượt giới hạn cho phép.", 413, request_id
            )(scope, receive, send)
        if expensive:
            key = (scope.get("client") or ("unknown",))[0]
            now = time.monotonic()
            if key not in self.requests and len(self.requests) >= 2048:
                self.requests = defaultdict(
                    deque, {k: v for k, v in self.requests.items() if v and now - v[-1] < 60}
                )
                if len(self.requests) >= 2048:
                    return await error(
                        "RATE_LIMIT",
                        "Hệ thống đang bận. Vui lòng thử lại sau.",
                        429,
                        request_id,
                        True,
                    )(scope, receive, send)
            history = self.requests[key]
            while history and now - history[0] >= 60:
                history.popleft()
            if len(history) >= settings.rate_limit_per_minute:
                return await error(
                    "RATE_LIMIT",
                    "Bạn đã gửi nhiều yêu cầu. Vui lòng thử lại sau một phút.",
                    429,
                    request_id,
                    True,
                )(scope, receive, send)
            history.append(now)
            if self.active >= settings.max_concurrent_work:
                return await error(
                    "BUSY",
                    "Hệ thống đang xử lý đủ số yêu cầu. Vui lòng thử lại.",
                    503,
                    request_id,
                    True,
                )(scope, receive, send)
            self.active += 1
        received = 0
        started = False

        async def bounded_receive():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise HTTPException(413, "REQUEST_TOO_LARGE")
            return message

        async def safe_send(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                protected = {
                    b"x-request-id",
                    b"x-content-type-options",
                    b"cache-control",
                    b"referrer-policy",
                }
                message["headers"] = [
                    (k, v) for k, v in message["headers"] if k.lower() not in protected
                ] + [
                    (b"x-request-id", request_id.encode()),
                    (b"x-content-type-options", b"nosniff"),
                    (b"cache-control", b"no-store"),
                    (b"referrer-policy", b"no-referrer"),
                ]
            await send(message)

        try:
            async with asyncio.timeout(settings.request_timeout_seconds):
                await self.app(scope, bounded_receive, safe_send)
        except TimeoutError:
            if not started:
                await error(
                    "TIMEOUT",
                    "Xử lý quá thời gian. Vui lòng thử lại hoặc nhập văn bản thủ công.",
                    504,
                    request_id,
                    True,
                )(scope, receive, safe_send)
        except Exception:
            if not started:
                await error(
                    "INTERNAL_ERROR",
                    "Chưa thể xử lý yêu cầu. Vui lòng thử lại.",
                    500,
                    request_id,
                    True,
                )(scope, receive, safe_send)
        finally:
            if expensive:
                self.active -= 1


app.add_middleware(Guard)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc):
    # Never serialize exc.errors(): it may contain private input and exception context.
    return error(
        "INVALID_INPUT",
        "Dữ liệu không hợp lệ. Hãy kiểm tra nội dung, sự đồng ý và giới hạn nhập.",
        422,
        request.state.request_id,
    )


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc):
    messages = {
        413: "Nội dung vượt giới hạn cho phép.",
        415: "Chỉ nhận ảnh PNG, JPEG hoặc WebP hợp lệ.",
        404: "Không tìm thấy dữ liệu mẫu yêu cầu.",
        422: "Chưa đọc được nội dung. Hãy kiểm tra và thử lại.",
        403: "Cần sự đồng ý trước khi xử lý nội dung.",
    }
    return error(
        str(exc.detail)
        if isinstance(exc.detail, str) and exc.detail.isupper()
        else "REQUEST_ERROR",
        messages.get(exc.status_code, "Chưa thể xử lý yêu cầu."),
        exc.status_code,
        request.state.request_id,
    )


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/api/v1/ready")
async def ready():
    return {
        "status": "ready",
        "llm_configured": settings.llm_configured,
        "ocr_available": bool(shutil.which("tesseract")),
        "model_status": "LIVE_AI" if settings.llm_configured else "RULE_ONLY_FALLBACK",
        "provider_label": settings.provider_label
        if settings.llm_configured
        else "Phân tích quy tắc giới hạn",
    }


def demos():
    try:
        return json.loads(settings.demo_data_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


@app.get("/api/v1/demo-cases")
async def demo_list():
    return {"cases": [{k: v for k, v in case.items() if k != "text"} for case in demos()]}


@app.get("/api/v1/demo-cases/{case_id}")
async def demo_detail(case_id: str):
    for case in demos():
        if case["id"] == case_id:
            return case
    raise HTTPException(404, "NOT_FOUND")


@app.post("/api/v1/conversations/normalize")
async def normalized(body: NormalizeInput):
    if not body.consent_to_process:
        raise HTTPException(403, "CONSENT_REQUIRED")
    try:
        return {"messages": normalize(body.text)}
    except ValueError:
        raise HTTPException(422, "INVALID_CONVERSATION") from None


@app.post("/api/v1/analysis", response_model=AnalysisResponse)
async def analysis(body: AnalysisInput):
    if not body.consent_to_process:
        raise HTTPException(403, "CONSENT_REQUIRED")
    try:
        return await analyze(body.text, consent_to_process=True, source_type=body.source_type)
    except ValueError:
        raise HTTPException(422, "INVALID_CONVERSATION") from None


@app.post("/api/v1/feedback")
async def feedback(body: FeedbackInput):
    return {"accepted": True, "stored": False}


@app.post(
    "/api/v1/ocr/extract",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["files", "consent_to_process"],
                        "additionalProperties": False,
                        "properties": {
                            "files": {
                                "type": "array",
                                "minItems": 1,
                                "maxItems": 5,
                                "items": {"type": "string", "format": "binary"},
                                "description": "1–5 ảnh PNG/JPEG/WebP, tối đa 5MiB và 12MP mỗi ảnh.",
                            },
                            "consent_to_process": {
                                "type": "string",
                                "enum": ["true"],
                                "description": "Đồng ý xử lý ảnh cục bộ; phải gửi chuỗi true.",
                            },
                        },
                    }
                }
            },
        }
    },
)
async def ocr(request: Request):
    from app.services.images import extract_ocr

    async with request.form(max_files=5, max_fields=1, max_part_size=1024) as form:
        if form.get("consent_to_process") != "true":
            raise HTTPException(403, "CONSENT_REQUIRED")
        files = form.getlist("files")
        if not files or not all(isinstance(file, UploadFile) for file in files):
            raise HTTPException(422, "INVALID_FILES")
        return await extract_ocr(files)


@app.post(
    "/api/v1/qr/decode",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["file"],
                        "additionalProperties": False,
                        "properties": {
                            "file": {
                                "type": "string",
                                "format": "binary",
                                "description": "Một ảnh QR PNG/JPEG/WebP, tối đa 5MiB và 12MP; chỉ giải mã, không mở URL.",
                            }
                        },
                    }
                }
            },
        }
    },
)
async def qr(request: Request):
    from app.services.images import decode_qr

    async with request.form(max_files=1, max_fields=0, max_part_size=1024) as form:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise HTTPException(422, "INVALID_FILE")
        return await decode_qr(file)


@app.post("/api/v1/payment-intent/check")
async def payment(body: PaymentInput):
    from app.services.qr import compare_intent

    return compare_intent(body)
