"""Read-only QR parsing. Only verified EMV CRC exposes payment fields."""

import math
import re
from urllib.parse import urlsplit

from app.models import PaymentInput

DISCLAIMER = "Không thấy mâu thuẫn không có nghĩa giao dịch an toàn. Không xác minh chủ tài khoản, không truy cập liên kết hay thực hiện thanh toán."


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def tlv(payload: str) -> dict[str, str]:
    fields = {}
    position = 0
    while position < len(payload):
        if (
            position + 4 > len(payload)
            or not payload[position : position + 4].isascii()
            or not payload[position : position + 4].isdigit()
        ):
            raise ValueError("INVALID_TLV")
        tag = payload[position : position + 2]
        size = int(payload[position + 2 : position + 4])
        position += 4
        if tag in fields or position + size > len(payload):
            raise ValueError("INVALID_TLV")
        fields[tag] = payload[position : position + size]
        position += size
    return fields


def parse_payload(payload: str) -> dict:
    fields = {}
    warnings = ["Chỉ giải mã nội dung QR cục bộ; chưa xác minh tính hợp pháp hay người nhận."]
    result = {"payload": payload, "format": "GENERIC", "fields": fields, "warnings": warnings}
    if re.match(r"^https?://", payload, re.I):
        result["format"] = "URL"
        try:
            parsed = urlsplit(payload)
            if parsed.hostname:
                fields["domain"] = parsed.hostname[:253]
        except ValueError:
            warnings.append("Liên kết không hợp lệ; không thể xác định tên miền.")
        warnings.append("Không mở liên kết và không kiểm tra uy tín tên miền.")
        return result
    if not payload.startswith("000201"):
        warnings.append(
            "Không nhận diện định dạng thanh toán; các trường số tiền/người nhận chưa biết."
        )
        return result
    try:
        if not payload.isascii():
            raise ValueError("UNSUPPORTED_EMV_ENCODING")
        parsed = tlv(payload)
        if not re.search(r"6304[0-9A-Fa-f]{4}$", payload) or crc16(
            payload[:-4].encode("utf-8")
        ) != int(payload[-4:], 16):
            raise ValueError("CRC")
        result["format"] = "EMV_MERCHANT_PRESENTED"
        if parsed.get("53") == "704" and "54" in parsed:
            amount = float(parsed["54"])
            if math.isfinite(amount) and 0 <= amount <= 1e15:
                fields["amount"] = amount
        elif "54" in parsed:
            warnings.append("Không so sánh số tiền: tiền tệ không phải VND hoặc chưa rõ.")
        if parsed.get("59"):
            fields["payee"] = parsed["59"]
            warnings.append(
                "Tên người nhận chỉ là dữ liệu tự khai trong QR, không xác minh chủ tài khoản."
            )
        if parsed.get("62"):
            additional = tlv(parsed["62"])
            if additional.get("08"):
                fields["purpose"] = additional["08"]
    except (ValueError, OverflowError):
        fields.clear()
        result["format"] = "UNVERIFIED_EMV"
        warnings.append(
            "Không xác thực được cấu trúc hoặc checksum EMV; không tin cậy các trường thanh toán."
        )
    return result


def compare_intent(body: PaymentInput) -> dict:
    decoded = parse_payload(body.qr_payload)
    comparisons = []
    for field in ("amount", "payee", "purpose"):
        claimed = getattr(body, "claimed_" + field)
        observed = decoded["fields"].get(field)
        if (
            claimed is None
            or observed is None
            or (isinstance(claimed, str) and not claimed.strip())
        ):
            status = "UNKNOWN"
            explanation = "Thiếu thông tin để đối chiếu; không suy ra từ tên miền hay tài khoản."
        else:
            same = (
                claimed == observed
                if field == "amount"
                else " ".join(str(claimed).casefold().split())
                == " ".join(str(observed).casefold().split())
            )
            status = "MATCH" if same else "MISMATCH"
            explanation = (
                "Không thấy mâu thuẫn trong trường dữ liệu đã cung cấp; chưa xác minh ngoài thực tế."
                if same
                else "Nội dung bạn khai và dữ liệu thực có trong QR khác nhau; cần xác minh lại trước khi thanh toán."
            )
        comparisons.append({"field": field, "status": status, "explanation": explanation})
    statuses = {c["status"] for c in comparisons}
    overall = (
        "MISMATCH_FOUND"
        if "MISMATCH" in statuses
        else "NO_OBSERVED_MISMATCH"
        if "MATCH" in statuses
        else "INSUFFICIENT_INFORMATION"
    )
    return {"overall_state": overall, "comparisons": comparisons, "disclaimer": DISCLAIMER}
