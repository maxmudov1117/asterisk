from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, field_validator
from app.models.enums import CallStatus


def normalize_phone(phone: str) -> str:
    phone = phone.strip().replace(" ", "").replace("-", "")
    if not phone.startswith("+"):
        phone = "+" + phone
    return phone


class CallCreate(BaseModel):
    phone: str
    campaign_id: int

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        return normalize_phone(v)


class PhonesBulkCreate(BaseModel):
    campaign_id: int
    phones: List[str]

    @field_validator("phones")
    @classmethod
    def validate_phones(cls, phones: List[str]) -> List[str]:
        return [normalize_phone(p) for p in phones if p.strip()]


class CallStatusUpdate(BaseModel):
    status: CallStatus
    duration: float = 0.0
    ivr_response: Optional[str] = None


class CallOut(BaseModel):
    id: int
    phone: str
    campaign_id: int
    status: CallStatus
    duration: float
    attempt_count: int
    last_attempt: Optional[datetime]
    ivr_response: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True
