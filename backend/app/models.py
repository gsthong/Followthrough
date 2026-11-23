"""Strict public transport and extraction schemas."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Signal(StrEnum):
    AUTHORITY_IMPERSONATION = "AUTHORITY_IMPERSONATION"
    UNREALISTIC_REWARD = "UNREALISTIC_REWARD"
    UPFRONT_PAYMENT_REQUIREMENT = "UPFRONT_PAYMENT_REQUIREMENT"
    URGENCY_PRESSURE = "URGENCY_PRESSURE"
    SECRECY_OR_ISOLATION = "SECRECY_OR_ISOLATION"
    PROGRESSIVE_COMMITMENT = "PROGRESSIVE_COMMITMENT"
    CREDENTIAL_OR_OTP_REQUEST = "CREDENTIAL_OR_OTP_REQUEST"
    REMOTE_ACCESS_REQUEST = "REMOTE_ACCESS_REQUEST"
    CHANNEL_SWITCHING = "CHANNEL_SWITCHING"
    CONTEXT_PAYMENT_MISMATCH = "CONTEXT_PAYMENT_MISMATCH"
    IDENTITY_VERIFICATION_GAP = "IDENTITY_VERIFICATION_GAP"
    PAYEE_CHANGE = "PAYEE_CHANGE"
    BENIGN_CONTEXT = "BENIGN_CONTEXT"
    SENSITIVE_PAYMENT_REQUEST = "SENSITIVE_PAYMENT_REQUEST"
    LINK_REQUEST = "LINK_REQUEST"


class Message(StrictModel):
    message_id: str
    speaker: Literal["USER", "OTHER", "UNKNOWN"]
    text: str


class TextInput(StrictModel):
    text: str = Field(min_length=1, max_length=20000)

    @model_validator(mode="after")
    def nonblank(self):
        if not self.text.strip():
            raise ValueError("empty text")
        return self


class AnalysisInput(TextInput):
    consent_to_process: bool
    source_type: Literal["TEXT", "SCREENSHOT_OCR", "DEMO_CASE"] = "TEXT"


class Evidence(StrictModel):
    evidence_id: str
    message_id: str
    quote: str = Field(min_length=1, max_length=4000)
    char_start: int = Field(ge=0)
    char_end: int = Field(ge=1)
    signal_type: Signal
    interpretation: str
    strength: Literal["WEAK", "MODERATE", "STRONG"]


class Stage(StrictModel):
    stage: Literal[
        "CONTACT", "TRUST_BUILDING", "COMMITMENT", "SENSITIVE_REQUEST", "PRESSURE", "UNKNOWN"
    ]
    first_observed_message_id: str
    supporting_evidence_ids: list[str]
    reasoning: str


class SensitiveAction(StrictModel):
    action_type: Literal[
        "SEND_MONEY",
        "DEPOSIT",
        "SHARE_OTP",
        "SHARE_CREDENTIALS",
        "INSTALL_APP",
        "REMOTE_ACCESS",
        "OPEN_LINK",
        "OTHER",
        "NONE",
    ]
    status: Literal["EXPLICIT", "IMPLIED", "NOT_OBSERVED"]
    evidence_ids: list[str]
    amount: float | None = None


Verdict = Literal["LOW_OBSERVED_RISK", "CAUTION", "HIGH_CONCERN", "INSUFFICIENT_EVIDENCE"]


class TimelinePoint(StrictModel):
    message_id: str
    risk_score: int = Field(ge=0, le=100)
    verdict: Verdict


class AnalysisResponse(StrictModel):
    case_id: str
    verdict: Verdict
    risk_score: int = Field(ge=0, le=100)
    summary_vi: str
    model_status: Literal["LIVE_AI", "RULE_ONLY_FALLBACK"]
    model_notice: str
    messages: list[Message]
    evidence: list[Evidence]
    stages: list[Stage]
    sensitive_actions: list[SensitiveAction]
    timeline: list[TimelinePoint]
    first_warning_message_id: str | None
    reason_codes: list[str]
    unknowns: list[str]
    contradictions: list[str]
    recommendations: list[str]
    data_provenance: list[str]
    safety_disclaimer: str
    analyzed_at: str


class ExtractedEvidence(StrictModel):
    message_id: str = Field(max_length=16)
    quote: str = Field(min_length=1, max_length=2000)
    signal_type: Signal
    strength: Literal["WEAK", "MODERATE", "STRONG"]


class Extraction(StrictModel):
    evidence: list[ExtractedEvidence] = Field(max_length=40)


class PaymentInput(StrictModel):
    claimed_amount: float | None = Field(default=None, ge=0, le=1e15, allow_inf_nan=False)
    claimed_payee: str | None = Field(default=None, max_length=200)
    claimed_purpose: str | None = Field(default=None, max_length=500)
    qr_payload: str = Field(min_length=1, max_length=8192)


class FeedbackInput(StrictModel):
    case_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    helpful: bool
