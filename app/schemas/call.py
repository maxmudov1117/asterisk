import re
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, field_validator
from app.models.enums import CallStatus


# E.164 ga yaqin: ixtiyoriy '+' va 7-15 ta raqam.
_PHONE_RE = re.compile(r"^\+?\d{7,15}$")


def normalize_phone(phone: str) -> str:
    """
    Raqamni tozalaydi va qat'iy tekshiradi.

    XAVFSIZLIK: bu qiymat keyinchalik Asterisk `.call` faylga
    (`Channel: SIP/trunk/{phone}`) yoziladi. Yangi qator yoki boshqa
    belgilar `.call` faylga direktiva (masalan `Application: System`)
    qo'shilishiga — ya'ni command injection ga olib kelishi mumkin.
    Shuning uchun faqat raqam va '+' ga ruxsat beramiz.
    """
    cleaned = re.sub(r"[\s\-().]", "", phone.strip())
    if not _PHONE_RE.match(cleaned):
        raise ValueError(f"Telefon raqami noto'g'ri: {phone!r}")
    if not cleaned.startswith("+"):
        cleaned = "+" + cleaned
    return cleaned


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
        valid: List[str] = []
        for p in phones:
            if not p or not p.strip():
                continue
            try:
                valid.append(normalize_phone(p))
            except ValueError:
                # Noto'g'ri raqamlarni jimgina o'tkazib yuboramiz (bulk import)
                continue
        return valid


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
