"""Conservative source-grounded, provisional ordinal rules (not a probability)."""

import re
import unicodedata

from app.models import Evidence, Message, Signal

INTERPRETATIONS = {
    "AUTHORITY_IMPERSONATION": "Nội dung tự xưng cơ quan có thẩm quyền; chưa được xác minh độc lập.",
    "UNREALISTIC_REWARD": "Lời hứa thu nhập hoặc lợi nhuận bất thường cần được kiểm chứng.",
    "UPFRONT_PAYMENT_REQUIREMENT": "Có yêu cầu trả tiền trước để mở khóa việc làm, thưởng hoặc rút tiền.",
    "URGENCY_PRESSURE": "Có thúc ép thời gian hoặc đe dọa làm giảm cơ hội kiểm chứng.",
    "SECRECY_OR_ISOLATION": "Có yêu cầu giữ bí mật hoặc tránh tham khảo người khác.",
    "PROGRESSIVE_COMMITMENT": "Có thêm yêu cầu đóng tiền sau cam kết trước đó.",
    "CREDENTIAL_OR_OTP_REQUEST": "Có yêu cầu cung cấp mã xác thực hoặc thông tin đăng nhập nhạy cảm.",
    "REMOTE_ACCESS_REQUEST": "Có yêu cầu cài hoặc cấp quyền điều khiển thiết bị từ xa.",
    "CHANNEL_SWITCHING": "Có đề nghị đổi sang kênh riêng; riêng điều này chưa đủ kết luận rủi ro cao.",
    "CONTEXT_PAYMENT_MISMATCH": "Mục đích thanh toán thay đổi cần được xác minh.",
    "IDENTITY_VERIFICATION_GAP": "Thông tin định danh quan trọng chưa được xác minh.",
    "PAYEE_CHANGE": "Có đề nghị thay đổi người nhận tiền; cần xác nhận qua kênh độc lập.",
    "BENIGN_CONTEXT": "Có dấu hiệu chủ động kiểm chứng hoặc bảo vệ thông tin; không chứng minh an toàn.",
    "SENSITIVE_PAYMENT_REQUEST": "Có đề cập yêu cầu chuyển tiền hoặc đặt cọc; bản thân không chứng minh gian lận.",
    "LINK_REQUEST": "Có yêu cầu mở liên kết; hệ thống không truy cập liên kết này.",
}
WEIGHTS = {
    "AUTHORITY_IMPERSONATION": 18,
    "UNREALISTIC_REWARD": 24,
    "UPFRONT_PAYMENT_REQUIREMENT": 38,
    "URGENCY_PRESSURE": 12,
    "SECRECY_OR_ISOLATION": 25,
    "PROGRESSIVE_COMMITMENT": 22,
    "CREDENTIAL_OR_OTP_REQUEST": 72,
    "REMOTE_ACCESS_REQUEST": 72,
    "CHANNEL_SWITCHING": 5,
    "CONTEXT_PAYMENT_MISMATCH": 22,
    "IDENTITY_VERIFICATION_GAP": 4,
    "PAYEE_CHANGE": 20,
    "BENIGN_CONTEXT": 0,
    "SENSITIVE_PAYMENT_REQUEST": 8,
    "LINK_REQUEST": 3,
}


def folded(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c)
    ).replace("đ", "d")


def parse_amount(text: str) -> float | None:
    """Only explicitly denominated VND values; no inference from bare account digits."""
    value = folded(text)
    match = re.search(
        r"(?<![\d\w])([0-9]+(?:[.,][0-9]+)*)\s*(trieu|tr\b|nghin|ngan|k\b|vnd|dong|d\b|₫)", value
    )
    if not match:
        return None
    digits, unit = match.groups()
    try:
        if unit in {"trieu", "tr", "nghin", "ngan", "k"}:
            number = float(digits.replace(",", "."))
            number *= 1_000_000 if unit in {"trieu", "tr"} else 1000
        else:
            number = float(digits.replace(".", "").replace(",", ""))
        return number if 0 <= number <= 1e15 else None
    except ValueError:
        return None


def is_advice_or_question(text: str) -> bool:
    s = folded(text)
    protective = re.search(
        r"\b(dung|cho|khong nen|khong bao gio|tuyet doi khong|khong)\s+(?:bao gio\s+)?(?:(?:gui|chia se|cung cap|doc|tiet lo|dua|nhap)\b.{0,35}\b(?:otp|mat khau|ma xac thuc|ma xac nhan)|(?:cai|tai)\s+(?:ung dung|app|anydesk|teamviewer)|cap quyen|chuyen tien|chuyen khoan|dong phi|nop tien|dat coc)\b",
        s,
    )
    question = "?" in s and re.search(
        r"(co phai|co can|co nen|duoc khong|co mat|phi gi|tai sao|la gi|bao nhieu|an toan|lua dao)",
        s,
    )
    return bool(protective or question)


def extract_rules(messages: list[Message]) -> list[Evidence]:
    result: list[Evidence] = []
    previous_payment = False
    for message in messages:
        # Sentence-level exclusions prevent safety advice from becoming a secret request.
        for part in re.finditer(r"(?:[^.!?\n]|(?<=\d)\.(?=\d))+[.!?]?", message.text):
            raw = part.group(0)
            quote = raw.strip()
            if not quote:
                continue
            start = part.start() + len(raw) - len(raw.lstrip())
            s = folded(quote)
            signals: list[str] = []
            benign = is_advice_or_question(quote)
            if benign:
                signals.append("BENIGN_CONTEXT")
            elif message.speaker != "USER":
                payment = bool(
                    re.search(
                        r"(chuyen (khoan|tien)|gui tien|dong (phi|tien)|nop (phi|tien)|dat coc|coc truoc|thanh toan|nap tien)",
                        s,
                    )
                )
                directive = bool(
                    re.search(
                        r"(gui|doc|cung cap|dua|nhap|cho|bao|chup|chuyen|can|phai|yeu cau|hay|vui long)",
                        s,
                    )
                )
                if payment:
                    signals.append("SENSITIVE_PAYMENT_REQUEST")
                if directive and re.search(
                    r"\b(otp|mat khau|ma xac (thuc|nhan)|ma dang nhap)\b", s
                ):
                    signals.append("CREDENTIAL_OR_OTP_REQUEST")
                if re.search(
                    r"(cai|tai|cap quyen|mo|bat).*(anydesk|teamviewer|dieu khien tu xa|truy cap tu xa)|cho.*dieu khien.*(may|thiet bi)",
                    s,
                ):
                    signals.append("REMOTE_ACCESS_REQUEST")
                if re.search(
                    r"(toi|chung toi|day la|ben).*\b(cong an|vien kiem sat|toa an|can bo|co quan dieu tra)\b",
                    s,
                ):
                    signals.append("AUTHORITY_IMPERSONATION")
                if re.search(
                    r"(cam ket|dam bao|bao dam).*(loi nhuan|sinh loi|lai)|loi nhuan.*\d+\s*%|viec nhe luong cao|thu nhap.*\d+.*(ngay|gio)",
                    s,
                ):
                    signals.append("UNREALISTIC_REWARD")
                if re.search(
                    r"(dong|nop|chuyen|nap|coc).*(truoc|mo khoa|kich hoat|nhan viec|nhan thuong|rut tien|hoan tien|lam nhiem vu)|muon (rut tien|nhan viec).*(dong|nop|chuyen)",
                    s,
                ):
                    signals.append("UPFRONT_PAYMENT_REQUIREMENT")
                if re.search(
                    r"(ngay bay gio|trong \d+ phut|het han|khoa (tai khoan|ho so)|bat giu|khong.*(se mat|bi phat)|gap|khan cap|han cuoi|suat cuoi)",
                    s,
                ):
                    signals.append("URGENCY_PRESSURE")
                if re.search(
                    r"(khong (duoc )?(noi|ke|bao)|dung (noi|ke|bao)|giu (kin|bi mat)|bi mat).*(ai|gia dinh|nguoi|chuyen|viec|nay)|chi.*hai.*biet",
                    s,
                ):
                    signals.append("SECRECY_OR_ISOLATION")
                if (
                    payment
                    and previous_payment
                    and re.search(r"(them|lan nua|tiep|nang cap|bo sung)", s)
                ):
                    signals.append("PROGRESSIVE_COMMITMENT")
                if re.search(r"(chuyen|sang|qua).*(telegram|zalo|nhom rieng)", s):
                    signals.append("CHANNEL_SWITCHING")
                if re.search(r"(doi|thay).*(tai khoan|nguoi nhan)|chuyen sang tai khoan khac", s):
                    signals.append("PAYEE_CHANGE")
                if re.search(r"(bam|nhan|mo|truy cap).*(https?://|lien ket|duong dan|link)", s):
                    signals.append("LINK_REQUEST")
                previous_payment = previous_payment or payment
            for signal in signals:
                result.append(
                    Evidence(
                        evidence_id=f"e{len(result) + 1}",
                        message_id=message.message_id,
                        quote=quote,
                        char_start=start,
                        char_end=start + len(quote),
                        signal_type=Signal(signal),
                        interpretation=INTERPRETATIONS[signal],
                        strength="STRONG" if WEIGHTS[signal] >= 38 else "MODERATE",
                    )
                )
    return result


def validate_evidence(items: list[Evidence], messages: list[Message]) -> list[Evidence]:
    sources = {m.message_id: m.text for m in messages}
    return [
        e
        for e in items
        if e.message_id in sources
        and e.char_start < e.char_end <= len(sources[e.message_id])
        and sources[e.message_id][e.char_start : e.char_end] == e.quote
    ]


def decide(evidence: list[Evidence], messages: list[Message]) -> tuple[int, str]:
    signals = {e.signal_type.value for e in evidence}
    score = min(100, sum(WEIGHTS[s] for s in signals))
    if signals <= {
        "BENIGN_CONTEXT",
        "SENSITIVE_PAYMENT_REQUEST",
        "URGENCY_PRESSURE",
        "LINK_REQUEST",
        "CHANNEL_SWITCHING",
    }:
        score = min(29, score)
    if score >= 60:
        return score, "HIGH_CONCERN"
    if score >= 30:
        return score, "CAUTION"
    substantive = sum(len(m.text.strip()) for m in messages)
    if (substantive < 100 and "BENIGN_CONTEXT" not in signals) or (
        len(messages) <= 3 and not signals - {"BENIGN_CONTEXT", "SENSITIVE_PAYMENT_REQUEST"}
    ):
        return score, "INSUFFICIENT_EVIDENCE"
    return score, "LOW_OBSERVED_RISK"
