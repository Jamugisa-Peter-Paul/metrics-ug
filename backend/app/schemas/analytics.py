from typing import Optional, Dict
from datetime import datetime
from pydantic import BaseModel, ConfigDict

class AnalyticsEventCreate(BaseModel):
    event_type: str
    event_category: str
    event_action: str
    dataset_id: Optional[int] = None
    session_id: Optional[str] = None
    referer: Optional[str] = None
    properties: Optional[Dict[str, object]] = None

class AnalyticsEventResponse(BaseModel):
    id: int
    event_type: str
    event_category: str
    event_action: str
    user_id: Optional[int] = None
    dataset_id: Optional[int] = None
    session_id: Optional[str] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    referer: Optional[str] = None
    properties: Optional[Dict[str, object]] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class UsageMetricCreate(BaseModel):
    metric_name: str
    metric_value: float
    metric_unit: Optional[str] = None
    dataset_id: Optional[int] = None
    user_id: Optional[int] = None
    time_period: str
    period_start: datetime
    period_end: datetime
    extra: Optional[Dict[str, object]] = None

class UsageMetricResponse(BaseModel):
    id: int
    metric_name: str
    metric_value: float
    metric_unit: Optional[str] = None
    dataset_id: Optional[int] = None
    user_id: Optional[int] = None
    time_period: str
    period_start: datetime
    period_end: datetime
    created_at: datetime
    extra: Optional[Dict[str, object]] = None

    model_config = ConfigDict(from_attributes=True)