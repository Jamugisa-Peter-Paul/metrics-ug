from typing import Optional
from datetime import datetime
from pydantic import BaseModel, ConfigDict

class UsageRecordCreate(BaseModel):
    dataset_id: Optional[int] = None
    api_key_id: Optional[int] = None
    endpoint: str
    units: float
    unit_type: str  # "api_call" or "download_mb"

class UsageRecordResponse(BaseModel):
    id: int
    user_id: int
    dataset_id: Optional[int] = None
    api_key_id: Optional[int] = None
    endpoint: str
    units: float
    unit_type: str
    amount_cents: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class UsageSummaryResponse(BaseModel):
    total_units: float
    total_amount_cents: int
    unit_breakdown: dict[str, float]
    amount_breakdown_cents: dict[str, int]