"""Preserve original Unicode text while assigning stable neutral speaker labels."""

import re

from app.models import Message

LABEL = re.compile(r"^\s*([^:\n]{1,40}):[ \t]*(.*)$")
USER = {"tôi", "mình", "bạn", "user", "me", "khách", "khách hàng", "ứng viên", "người dùng"}
OTHER = {
    "other",
    "người lạ",
    "đối phương",
    "nhà tuyển dụng",
    "tuyển dụng",
    "shop",
    "người bán",
    "chủ trọ",
    "người khác",
    "người đối thoại",
    "người tuyển",
    "người liên hệ",
    "người cho thuê",
    "chị",
    "người thân",
    "đồng nghiệp",
    "cửa hàng",
    "a",
    "b",
}


def normalize(text: str) -> list[Message]:
    if not text.strip() or len(text) > 20000:
        raise ValueError("INVALID_TEXT")
    rows: list[tuple[str, str]] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        match = LABEL.match(line)
        speaker = "UNKNOWN"
        value = line.strip()
        if match and not match.group(1).lower().startswith(("http", "https")):
            label, value = match.groups()
            label = label.casefold().strip()
            speaker = "USER" if label in USER else "OTHER" if label in OTHER else "UNKNOWN"
        if value.strip():
            rows.append((speaker, value))
    if not rows or len(rows) > 80:
        raise ValueError("MESSAGE_LIMIT")
    return [
        Message(message_id=f"m{i}", speaker=speaker, text=value)
        for i, (speaker, value) in enumerate(rows, 1)
    ]
