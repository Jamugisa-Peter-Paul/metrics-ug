from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Float
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base

class UnitType(enum.Enum):
    API_CALL = "api_call"
    DOWNLOAD_MB = "download_mb"

class UsageEvent(Base):
    __tablename__ = "usage_events"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    dataset_id = Column(Integer, ForeignKey("datasets.id"), nullable=True)
    api_key_id = Column(Integer, ForeignKey("api_keys.id"), nullable=True)

    endpoint = Column(String(200), nullable=False)
    units = Column(Float, nullable=False)
    unit_type = Column(String(50), nullable=False)  # mirrors UnitType.value
    amount_cents = Column(Integer, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    user = relationship("User")
    dataset = relationship("Dataset")
    api_key = relationship("APIKey")