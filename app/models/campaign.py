from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Enum
from sqlalchemy.orm import relationship
from app.db.base import Base
from app.models.enums import CampaignStatus


class Campaign(Base):
    __tablename__ = "campaigns"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    audio_file = Column(String(500), nullable=True)
    status = Column(Enum(CampaignStatus), default=CampaignStatus.draft, nullable=False)

    # Jadval
    schedule_start = Column(String(5), default="09:00", nullable=False)
    schedule_end = Column(String(5), default="20:00", nullable=False)

    # Qo'ng'iroq sozlamalari
    max_retries = Column(Integer, default=3, nullable=False)
    retry_time = Column(Integer, default=60, nullable=False)   # soniya
    wait_time = Column(Integer, default=30, nullable=False)    # soniya

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    calls = relationship("Call", back_populates="campaign", cascade="all, delete-orphan")
