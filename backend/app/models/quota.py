from sqlalchemy import Column, Integer, DateTime, ForeignKey
from sqlalchemy.sql import func

from app.core.database import Base

class UserQuota(Base):
    __tablename__ = "user_quotas"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    storage_mb = Column(Integer, default=1024)
    download_mb_per_month = Column(Integer, default=1024)
    api_calls_per_month = Column(Integer, default=100000)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())