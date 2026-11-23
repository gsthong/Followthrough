"""Documentation schema must preserve the actual bounded manual upload contract."""

from app.main import app


def test_ocr_upload_documented_with_explicit_consent():
    operation = app.openapi()["paths"]["/api/v1/ocr/extract"]["post"]
    body = operation["requestBody"]
    assert body["required"] is True
    schema = body["content"]["multipart/form-data"]["schema"]
    assert set(schema["required"]) == {"files", "consent_to_process"}
    assert schema["properties"]["files"]["maxItems"] == 5
    assert schema["properties"]["files"]["items"]["format"] == "binary"
    assert schema["properties"]["consent_to_process"]["enum"] == ["true"]


def test_qr_upload_documented_as_single_binary_file():
    operation = app.openapi()["paths"]["/api/v1/qr/decode"]["post"]
    schema = operation["requestBody"]["content"]["multipart/form-data"]["schema"]
    assert schema["required"] == ["file"]
    assert schema["properties"]["file"]["format"] == "binary"
    assert schema["additionalProperties"] is False
