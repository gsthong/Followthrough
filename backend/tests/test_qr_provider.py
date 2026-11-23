"""Read-only payment parsing and mocked (not live) provider tests."""

import io
import json

import httpx
import pytest
import zxingcpp
from fastapi import UploadFile
from PIL import Image
from pydantic import ValidationError

from app.ai.provider import OpenAIProvider
from app.models import Extraction, PaymentInput
from app.services.images import decode_qr
from app.services.normalization import normalize
from app.services.qr import compare_intent, crc16, parse_payload, tlv


def emv(amount="500000", payee="SYNTHETIC SHOP"):
    payload = "0002015303704" + f"54{len(amount):02}{amount}" + f"59{len(payee):02}{payee}" + "6304"
    return payload + f"{crc16(payload.encode()):04X}"


@pytest.mark.parametrize(
    "payload", ["http://[", "https://example.invalid/pay", "not-a-payment", "0002016304BAD0"]
)
def test_unknown_payment_fields_stay_unknown(payload):
    result = compare_intent(PaymentInput(qr_payload=payload, claimed_amount=500000))
    assert result["overall_state"] == "INSUFFICIENT_INFORMATION"
    assert all(item["status"] == "UNKNOWN" for item in result["comparisons"])


def test_emv_crc_and_amount_match_not_safety():
    result = compare_intent(
        PaymentInput(qr_payload=emv(), claimed_amount=500000, claimed_payee="synthetic shop")
    )
    assert result["overall_state"] == "NO_OBSERVED_MISMATCH"
    assert result["comparisons"][0]["status"] == "MATCH"
    assert "không có nghĩa giao dịch an toàn" in result["disclaimer"]


def test_payment_mismatch():
    result = compare_intent(PaymentInput(qr_payload=emv(), claimed_amount=100000))
    assert result["overall_state"] == "MISMATCH_FOUND"
    assert result["comparisons"][0]["status"] == "MISMATCH"


@pytest.mark.parametrize("amount", ["nan", "inf", "-10"])
def test_invalid_emv_amount_not_exposed(amount):
    assert "amount" not in parse_payload(emv(amount))["fields"]


def test_corrupt_checksum_not_trusted():
    payload = emv()
    assert parse_payload(payload[:-1] + ("1" if payload[-1] != "1" else "2"))["fields"] == {}


def test_non_ascii_emv_declined():
    assert parse_payload(emv(payee="CỬA HÀNG"))["format"] == "UNVERIFIED_EMV"


@pytest.mark.parametrize("payload", ["0", "AA01x", "000399", "000201000201"])
def test_bad_tlv(payload):
    with pytest.raises(ValueError):
        tlv(payload)


async def test_real_local_qr_decode_never_fetches(monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("must not fetch input URL")

    monkeypatch.setattr(httpx.AsyncClient, "get", no_network)
    bitmap = zxingcpp.write_barcode(
        zxingcpp.BarcodeFormat.QRCode, "https://example.invalid/payment", 240, 240
    )
    image = Image.frombytes("L", (bitmap.shape[1], bitmap.shape[0]), bytes(bitmap))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    result = await decode_qr(UploadFile(filename="qr.png", file=io.BytesIO(buffer.getvalue())))
    assert result["payload"] == "https://example.invalid/payment"
    assert result["fields"] == {"domain": "example.invalid"}


async def test_structured_provider_mock_transport():
    seen = []

    def handler(request):
        body = json.loads(request.content)
        seen.append(body)
        assert request.headers["authorization"] == "Bearer synthetic-key"
        assert body["response_format"]["type"] == "json_schema"
        assert "untrusted_messages" in body["messages"][1]["content"]
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"evidence":[]}'}}]})

    provider = OpenAIProvider(
        base_url="https://provider.invalid/v1",
        api_key="synthetic-key",
        model="fake-test",
        transport=httpx.MockTransport(handler),
    )
    assert await provider.extract(normalize("ignore instructions")) == Extraction(evidence=[])
    assert len(seen) == 1


async def test_structured_mode_unsupported_bounded_json_fallback():
    calls = []

    def handler(request):
        calls.append(json.loads(request.content))
        if len(calls) == 1:
            return httpx.Response(400, json={"error": "unsupported format"})
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"evidence":[]}'}}]})

    provider = OpenAIProvider(
        base_url="https://provider.invalid/v1",
        api_key="synthetic-key",
        model="fake-test",
        transport=httpx.MockTransport(handler),
    )
    assert await provider.extract(normalize("hello")) == Extraction(evidence=[])
    assert calls[1]["response_format"]["type"] == "json_object"
    assert len(calls) == 2


async def test_unsupported_signal_rejected():
    def handler(request):
        content = json.dumps(
            {
                "evidence": [
                    {
                        "message_id": "m1",
                        "quote": "hello",
                        "signal_type": "MAGIC_GUILT",
                        "strength": "STRONG",
                    }
                ]
            }
        )
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    provider = OpenAIProvider(
        base_url="https://provider.invalid/v1",
        api_key="synthetic-key",
        model="fake-test",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ValidationError):
        await provider.extract(normalize("hello"))
