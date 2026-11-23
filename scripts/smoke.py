"""Real HTTP smoke against running backend or frontend same-origin proxy.
Run BEFORE_BASE_URL=http://127.0.0.1:3000 python3 scripts/smoke.py.
"""
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = os.environ.get("BEFORE_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


def request(path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = Request(BASE + path, data=data, headers={"Content-Type": "application/json"} if data else {})
    with urlopen(req, timeout=60) as response:
        return json.load(response)


def main():
    assert request("/health")["status"] == "ok"
    ready = request("/api/v1/ready")
    print("Readiness:", json.dumps(ready, ensure_ascii=False))
    cases = request("/api/v1/demo-cases")["cases"]
    expected = {"job-deposit": "HIGH_CONCERN", "family-payment": "LOW_OBSERVED_RISK", "rental-unknown": "INSUFFICIENT_EVIDENCE"}
    for case in cases:
        if case["id"] not in expected:
            continue
        demo = request("/api/v1/demo-cases/" + case["id"])
        assert demo["synthetic"] is True
        result = request("/api/v1/analysis", {"text": demo["text"], "consent_to_process": True, "source_type": "DEMO_CASE"})
        assert result["verdict"] == expected[case["id"]], (case["id"], result["verdict"])
        messages = {m["message_id"]: m["text"] for m in result["messages"]}
        for e in result["evidence"]:
            assert messages[e["message_id"]][e["char_start"]:e["char_end"]] == e["quote"]
        assert result["recommendations"]
        print(case["id"], result["verdict"], result["model_status"], f"{len(result['evidence'])} grounded items")
    try:
        request("/api/v1/analysis", {"text": "Một hội thoại chưa có đồng ý.", "consent_to_process": False})
        raise AssertionError("Missing consent was accepted")
    except HTTPError as exc:
        assert exc.code in (400, 403, 422), exc.code
        body = json.load(exc)
        assert "error" in body and body["error"]["request_id"]
    check = request("/api/v1/payment-intent/check", {"claimed_amount": 500000, "qr_payload": "https://example.invalid/not-visited"})
    assert check["overall_state"] == "INSUFFICIENT_INFORMATION"
    print("PASS: health, readiness, three demos, quote grounding, consent denial and unknown QR amount.")


if __name__ == "__main__":
    main()
