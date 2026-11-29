"""Conservative speaker/assignment attribution from exact transcript evidence only."""

import re
import unicodedata


def _fold(value):
    return "".join(
        char
        for char in unicodedata.normalize("NFD", value.casefold())
        if not unicodedata.combining(char)
    ).replace("đ", "d")


def attribution(source_text, quote, people, source_actor_id=None):
    """Return source-backed attribution; uploader identity is never a transcript speaker.

    ponytail: recognizes labeled-line assignments only; add structured speaker segments
    when timestamped/verified transcript identities become available.
    """
    from app.engine import _resolve_person_ref

    people = people if isinstance(people, dict) else {person.id: person for person in people}
    result = {
        "requester_id": None,
        "requester_name": None,
        "assignee_id": None,
        "speaker_id": None,
        "speaker_label": None,
        "uncertainties": [],
    }
    if not quote or not isinstance(source_text, str):
        result["uncertainties"].append("Thiếu trích dẫn nguồn để xác định người nói.")
        return result
    first = source_text.find(quote)
    if first < 0 or source_text.find(quote, first + 1) >= 0:
        result["uncertainties"].append("Trích dẫn không có vị trí duy nhất trong nguồn.")
        return result
    # Quote may start after a label or contain label itself; only its own line is authority.
    line_start = source_text.rfind("\n", 0, first) + 1
    line_end = source_text.find("\n", first)
    line = source_text[line_start : line_end if line_end >= 0 else len(source_text)]
    label = re.match(r"^\s*([^:\n]{1,120}):\s*(.*)$", line)
    if not label or "\n" in quote:
        result["uncertainties"].append("Chưa xác minh được người nói từ nhãn dòng nguồn.")
        return result
    raw_label, content = label.groups()
    result["speaker_label"] = raw_label.strip()
    speaker_id = _resolve_person_ref(raw_label, people)
    result["speaker_id"] = speaker_id
    if speaker_id is None:
        result["uncertainties"].append("Nhãn người nói chưa ánh xạ duy nhất tới thành viên.")
    folded = _fold(content)
    # Questions, quoted/forwarded speech, hypotheticals and negations are not assignments.
    if (
        "?" in content
        or re.search(
            r"\b(neu|hay la|co the|co nen|chua chot|khong giao|dung|bao noi|trich dan|forward|chuyen tiep)\b",
            folded,
        )
        or any(mark in content for mark in ('"', "“", "”"))
    ):
        result["uncertainties"].append("Dòng nguồn chưa phải phân công trực tiếp đã xác định.")
        return result
    if re.match(r"\s*(minh|toi|to|em|t)\b", folded):
        result["assignee_id"] = speaker_id
        return result
    # Only explicit name followed by an action verb at start of the same source line.
    assignment = re.match(
        r"^\s*(?:nho |giao cho |de nghi |yeu cau )?(.{1,120}?)\s+(?:hay\s+)?(lam|hoan thien|hoan thanh|viet|chuan bi|phu trach|xu ly|kiem tra|gui|tao|sua|cap nhat)\b",
        folded,
    )
    if not assignment:
        return result
    name = assignment.group(1).strip()
    assignee_id = _resolve_person_ref(name, people)
    result["assignee_id"] = assignee_id
    if assignee_id is None:
        result["uncertainties"].append("Người được phân công chưa ánh xạ duy nhất tới thành viên.")
        return result
    if speaker_id and assignee_id != speaker_id:
        result["requester_id"] = speaker_id
        result["requester_name"] = people[speaker_id].display_name
    return result
