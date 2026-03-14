from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class BlacklistCreate(BaseModel):
    phone: str
    reason: Optional[str] = None


class BlacklistOut(BaseModel):
    id: int
    phone: str
    reason: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True
