from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator


class LeadSource(str, Enum):
    INSTAGRAM = "instagram"
    WEBSITE = "website"
    UNKNOWN = "unknown"


class LeadStatus(str, Enum):
    NEW = "New"
    QUALIFYING = "Qualifying"
    SCORED = "Scored"
    FOLLOW_UP_SENT = "Follow-up Sent"
    HANDED_OVER = "Handed Over"
    CLOSED = "Closed"
    OPTED_OUT = "Opted-out"


class ScoreTier(str, Enum):
    HOT = "Hot"
    WARM = "Warm"
    COLD = "Cold"


class Lead(BaseModel):
    id: str = Field(..., description="Unique lead ID")
    name: Optional[str] = Field(None, description="Lead full name")
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    source: str = Field(..., description="Lead source (e.g., 'instagram', 'website')")
    payload: Dict[str, Any] = Field(default_factory=dict, description="Raw payload data")
    status: Optional[str] = Field(LeadStatus.NEW.value, description="Lead processing status")
    event_id: Optional[str] = Field(None, description="Optional webhook/event ID for idempotency")


class InstagramLeadInput(BaseModel):
    event_id: Optional[str] = None
    sender_id: Optional[str] = None
    username: Optional[str] = None
    full_name: Optional[str] = None
    email: Optional[EmailStr] = None
    message: str = Field(..., min_length=1)
    channel_type: str = Field(default="dm")


class WebsiteLeadInput(BaseModel):
    event_id: Optional[str] = None
    lead_id: Optional[str] = None
    full_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    company: Optional[str] = None
    message: str = Field(..., min_length=1)
    budget: Optional[str] = None
    timeline: Optional[str] = None


class CaptureRequest(BaseModel):
    source: Literal["instagram", "website"]
    data: Dict[str, Any]

    @field_validator("data")
    @classmethod
    def validate_non_empty(cls, v: Dict[str, Any]) -> Dict[str, Any]:
        if not v:
            raise ValueError("data payload cannot be empty")
        return v


class QualificationData(BaseModel):
    need: Optional[str] = None
    budget: Optional[str] = None
    timeline: Optional[str] = None
    decision_maker: Optional[str] = None
    company_or_location: Optional[str] = None
    contact_summary: Optional[str] = None
    missing_fields: List[str] = Field(default_factory=list)
    clarifying_questions: List[str] = Field(default_factory=list)


class ScoreResult(BaseModel):
    score: ScoreTier
    reason: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    signals: List[str] = Field(default_factory=list)
    action: str
    requires_human_handover: bool = False
    prompt_injection_detected: bool = False
    sensitive_flag: bool = False
    opted_out: bool = False
    processed_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())