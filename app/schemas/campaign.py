from datetime import datetime
from typing import Optional
from pydantic import BaseModel, field_validator
from app.models.enums import CampaignStatus


class CampaignCreate(BaseModel):
    name: str
    schedule_start: str = "09:00"
    schedule_end: str = "20:00"
    max_retries: int = 3
    retry_time: int = 60
    wait_time: int = 30

    @field_validator("schedule_start", "schedule_end")
    @classmethod
    def validate_time_format(cls, v: str) -> str:
        try:
            h, m = v.split(":")
            assert 0 <= int(h) <= 23 and 0 <= int(m) <= 59
        except Exception:
            raise ValueError("Vaqt formati HH:MM bo'lishi kerak")
        return v


class CampaignUpdate(BaseModel):
    name: Optional[str] = None
    schedule_start: Optional[str] = None
    schedule_end: Optional[str] = None
    max_retries: Optional[int] = None
    retry_time: Optional[int] = None
    wait_time: Optional[int] = None


class CampaignOut(BaseModel):
    id: int
    name: str
    audio_file: Optional[str]
    status: CampaignStatus
    schedule_start: str
    schedule_end: str
    max_retries: int
    retry_time: int
    wait_time: int
    created_at: datetime

    # Statistika (qo'shimcha hisoblangan)
    total_calls: Optional[int] = 0
    answered_calls: Optional[int] = 0
    answer_rate: Optional[float] = 0.0

    class Config:
        from_attributes = True
