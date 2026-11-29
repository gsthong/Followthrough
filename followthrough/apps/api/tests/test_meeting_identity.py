"""Pure synthetic attribution tests; no model or database calls."""

from types import SimpleNamespace

import pytest

from app.meeting_identity import attribution


def people():
    return {
        "p-bao": SimpleNamespace(id="p-bao", display_name="Bảo", aliases=["Bao"]),
        "p-an": SimpleNamespace(id="p-an", display_name="An", aliases=["anh An"]),
        "p-tuan": SimpleNamespace(id="p-tuan", display_name="Tuấn", aliases=["Tuan"]),
    }


def test_explicit_assignment_uses_source_speaker_not_uploader():
    text = "Bảo: An hoàn thiện tài liệu API nhé.\nAn: Mình nhận việc."
    result = attribution(text, "An hoàn thiện tài liệu API nhé.", people(), source_actor_id="tuan")
    assert result["speaker_id"] == "p-bao"
    assert result["speaker_label"] == "Bảo"
    assert result["requester_id"] == "p-bao" and result["requester_name"] == "Bảo"
    assert result["assignee_id"] == "p-an"
    assert not result["uncertainties"]


def test_self_commitment_is_not_assignment_from_uploader():
    text = "Bảo: Ai làm tài liệu?\nAn: Mình làm tài liệu API."
    result = attribution(text, "Mình làm tài liệu API.", people(), source_actor_id="bao")
    assert result["speaker_id"] == "p-an" and result["assignee_id"] == "p-an"
    assert result["requester_id"] is None and result["requester_name"] is None


def test_ambiguous_assignee_never_guessed():
    members = people()
    members["other-an"] = SimpleNamespace(id="other-an", display_name="Nguyễn An", aliases=["An"])
    result = attribution("Bảo: An làm slide nhé.", "An làm slide nhé.", members)
    assert result["assignee_id"] is None and result["requester_id"] is None
    assert result["uncertainties"]


@pytest.mark.parametrize(
    "text,quote",
    [
        ("An làm slide nhé.", "An làm slide nhé."),
        ("Bảo: An làm slide nhé.\nTuấn: An làm slide nhé.", "An làm slide nhé."),
        ("Bảo: Chưa rõ ai làm.", "Invented quote"),
    ],
)
def test_unlabeled_duplicate_or_missing_quotes_do_not_use_uploader(text, quote):
    result = attribution(text, quote, people(), source_actor_id="bao")
    assert result["requester_id"] is None and result["speaker_id"] is None
    assert result["uncertainties"]


def test_forwarded_question_and_unresolved_speaker_do_not_assert_requester():
    for line in [
        "Bảo: Nếu An làm slide thì sao?",
        'Bảo: "An làm slide" là lời người khác.',
        "Người chưa rõ: An làm slide nhé.",
    ]:
        result = attribution(line, line.split(": ", 1)[1], people(), source_actor_id="bao")
        assert result["requester_id"] is None
        assert result["uncertainties"]
