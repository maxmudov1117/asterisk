from typing import Optional
from pydantic import BaseModel


class OverallStats(BaseModel):
    total: int
    answered: int
    no_answer: int
    busy: int
    failed: int
    blacklisted: int
    pending: int
    answer_rate: float


class CampaignStats(BaseModel):
    campaign_id: int
    campaign_name: str
    total_calls: int
    answered: int
    answer_rate: float


class DailyReport(BaseModel):
    date: str
    total_calls: int
    answered: int
    success_rate: float
    peak_hour: Optional[str] = None
