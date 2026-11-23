"""Stateless analysis entrypoint shared by HTTP and evaluation scripts."""

import asyncio
from datetime import UTC, datetime
from uuid import uuid4

from app.config import settings
from app.models import AnalysisResponse, SensitiveAction, Stage, TimelinePoint
from app.services.normalization import normalize
from app.services.rules import (
    INTERPRETATIONS,
    decide,
    extract_rules,
    folded,
    parse_amount,
    validate_evidence,
)

SUMMARY = {
    "HIGH_CONCERN": "Có yêu cầu nhạy cảm hoặc nhiều dấu hiệu phối hợp đáng lo. Nên dừng và xác minh độc lập trước khi hành động.",
    "CAUTION": "Có dấu hiệu cần làm rõ trước khi tiếp tục. Chưa đủ cơ sở kết luận người liên hệ có hành vi gian lận.",
    "LOW_OBSERVED_RISK": "Chưa quan sát thấy tổ hợp dấu hiệu rủi ro cao trong nội dung này. Điều đó không có nghĩa giao dịch đã an toàn.",
    "INSUFFICIENT_EVIDENCE": "Thông tin còn quá ít để đánh giá. Hãy xác minh người nhận, mục đích và điều kiện trước khi chuyển tiền.",
}
DISCLAIMER = "Chỉ số 0–100 là thang quy tắc chưa hiệu chuẩn, không phải xác suất lừa đảo. BEFORE hỗ trợ tham khảo, không kết luận tội danh hay bảo đảm giao dịch an toàn."


async def analyze(
    text: str, *, consent_to_process: bool = True, source_type: str = "TEXT", provider=None
) -> AnalysisResponse:
    if not consent_to_process:
        raise ValueError("CONSENT_REQUIRED")
    messages = normalize(text)
    evidence = extract_rules(messages)
    live = False
    if provider is None:
        from app.ai.provider import configured_provider

        provider = configured_provider()
    if provider is not None:
        try:
            async with asyncio.timeout(settings.llm_timeout_seconds):
                extraction = await provider.extract(messages)
            sources = {m.message_id: m for m in messages}
            from app.models import Evidence

            for item in extraction.evidence:
                source = sources.get(item.message_id)
                if source is None or source.speaker == "USER":
                    continue
                from app.services.rules import is_advice_or_question

                if is_advice_or_question(source.text):
                    continue
                start = source.text.find(item.quote)
                if start < 0:
                    continue
                if any(
                    e.message_id == item.message_id and e.signal_type == item.signal_type
                    for e in evidence
                ):
                    continue
                evidence.append(
                    Evidence(
                        evidence_id=f"e{len(evidence) + 1}",
                        message_id=item.message_id,
                        quote=item.quote,
                        char_start=start,
                        char_end=start + len(item.quote),
                        signal_type=item.signal_type,
                        strength=item.strength,
                        interpretation=INTERPRETATIONS[item.signal_type.value],
                    )
                )
            live = True
        except Exception:
            # Provider failures never expose raw inputs, responses, credentials or stack traces.
            live = False
    evidence = validate_evidence(evidence, messages)
    score, verdict = decide(evidence, messages)
    timeline = []
    for index, message in enumerate(messages, 1):
        # Deliberately recompute using ONLY this prefix, never full-dialogue model extraction.
        prefix = messages[:index]
        prefix_score, prefix_verdict = decide(extract_rules(prefix), prefix)
        timeline.append(
            TimelinePoint(
                message_id=message.message_id, risk_score=prefix_score, verdict=prefix_verdict
            )
        )
    actions = []
    for e in evidence:
        action = None
        if e.signal_type == "CREDENTIAL_OR_OTP_REQUEST":
            action = (
                "SHARE_OTP"
                if "otp" in folded(e.quote) or "ma xac" in folded(e.quote)
                else "SHARE_CREDENTIALS"
            )
        elif e.signal_type == "REMOTE_ACCESS_REQUEST":
            action = "REMOTE_ACCESS"
        elif e.signal_type == "SENSITIVE_PAYMENT_REQUEST":
            action = "DEPOSIT" if "coc" in folded(e.quote) else "SEND_MONEY"
        elif e.signal_type == "LINK_REQUEST":
            action = "OPEN_LINK"
        if action:
            actions.append(
                SensitiveAction(
                    action_type=action,
                    status="EXPLICIT",
                    evidence_ids=[e.evidence_id],
                    amount=parse_amount(e.quote) if action in {"SEND_MONEY", "DEPOSIT"} else None,
                )
            )
    stages = []
    for stage, signals in [
        (
            "SENSITIVE_REQUEST",
            {"CREDENTIAL_OR_OTP_REQUEST", "REMOTE_ACCESS_REQUEST", "SENSITIVE_PAYMENT_REQUEST"},
        ),
        ("PRESSURE", {"URGENCY_PRESSURE", "SECRECY_OR_ISOLATION"}),
        ("COMMITMENT", {"UPFRONT_PAYMENT_REQUIREMENT", "PROGRESSIVE_COMMITMENT"}),
        ("TRUST_BUILDING", {"AUTHORITY_IMPERSONATION", "UNREALISTIC_REWARD"}),
    ]:
        support = [e for e in evidence if e.signal_type.value in signals]
        if support:
            stages.append(
                Stage(
                    stage=stage,
                    first_observed_message_id=support[0].message_id,
                    supporting_evidence_ids=[e.evidence_id for e in support],
                    reasoning=support[0].interpretation,
                )
            )
    stages.sort(key=lambda stage: int(stage.first_observed_message_id[1:]))
    return AnalysisResponse(
        case_id=uuid4().hex,
        verdict=verdict,
        risk_score=score,
        summary_vi=SUMMARY[verdict],
        model_status="LIVE_AI" if live else "RULE_ONLY_FALLBACK",
        model_notice="Đã dùng AI để trích xuất bằng chứng; dòng thời gian vẫn là phân tích quy tắc độc lập theo từng tiền tố."
        if live
        else "Phân tích giới hạn bằng quy tắc; chưa có kết quả từ mô hình AI trực tiếp. Dòng thời gian không phải hiệu năng AI đã đo.",
        messages=messages,
        evidence=evidence,
        stages=stages,
        sensitive_actions=actions,
        timeline=timeline,
        first_warning_message_id=next(
            (p.message_id for p in timeline if p.verdict in {"CAUTION", "HIGH_CONCERN"}), None
        ),
        reason_codes=sorted(
            {e.signal_type.value for e in evidence if e.signal_type != "BENIGN_CONTEXT"}
        ),
        unknowns=[
            "Chưa xác minh danh tính và quyền sở hữu tài khoản người nhận.",
            "Không có dữ liệu uy tín bên ngoài; không truy cập liên kết trong nội dung.",
        ],
        contradictions=[],
        recommendations=[
            "Tạm dừng chia sẻ mã OTP, mật khẩu hoặc quyền điều khiển thiết bị.",
            "Xác minh qua số liên hệ/kênh chính thức do bạn tự tìm độc lập, không dùng thông tin trong yêu cầu đáng ngờ.",
            "Kiểm tra người nhận, số tiền và điều kiện bằng văn bản trước khi chuyển; nếu đã gửi tiền, liên hệ ngân hàng qua kênh chính thức.",
        ],
        data_provenance=[
            {"TEXT": "USER_TEXT", "SCREENSHOT_OCR": "OCR", "DEMO_CASE": "SYNTHETIC_CASE"}.get(
                source_type, "USER_TEXT"
            )
        ]
        + (["MODEL_INFERENCE"] if live else []),
        safety_disclaimer=DISCLAIMER,
        analyzed_at=datetime.now(UTC).isoformat(),
    )
