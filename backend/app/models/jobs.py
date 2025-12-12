from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.core.database import Base

class DatasetJob(Base):
    __tablename__ = "dataset_jobs"

    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id"), nullable=False)
    job_type = Column(String(50), nullable=False)
    status = Column(String(50), nullable=False, default="pending")
    logs = Column(Text, nullable=True)
    submitted_at = Column(DateTime(timezone=True), server_default=func.now())

    dataset = relationship("Dataset")