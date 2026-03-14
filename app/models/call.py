from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Enum, Text
from sqlalchemy.orm import relationship
from app.db.base import Base
from app.models.enums import CallStatus


class Call(Base):
    __tablename__ = "calls"

    id = Column(Integer, primary_key=True, index=True)
    phone = Column(String(20), nullable=False, index=True)
    campaign_id = Column(Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False)

    status = Column(Enum(CallStatus), default=CallStatus.pending, nullable=False, index=True)
    duration = Column(Float, default=0.0)
    attempt_count = Column(Integer, default=0, nullable=False)
    last_attempt = Column(DateTime, nullable=True)
    ivr_response = Column(String(10), nullable=True)   # IVR da bosilgan tugma
    call_file_path = Column(String(500), nullable=True)  # .call fayl yo'li

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    campaign = relationship("Campaign", back_populates="calls")
    results = relationship("CallResult", back_populates="call", cascade="all, delete-orphan")


class CallResult(Base):
    __tablename__ = "call_results"

    id = Column(Integer, primary_key=True, index=True)
    call_id = Column(Integer, ForeignKey("calls.id", ondelete="CASCADE"), nullable=False)
    result = Column(String(100), nullable=True)
    notes = Column(Text, nullable=True)
    recorded_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    call = relationship("Call", back_populates="results")
