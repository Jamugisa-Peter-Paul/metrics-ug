from typing import Optional
from datetime import datetime
from pydantic import BaseModel, ConfigDict

class MarketplaceItemCreate(BaseModel):
    title: str
    description: Optional[str] = None
    license: Optional[str] = None
    price_cents: int
    trial_available: bool = False

class MarketplaceItemResponse(BaseModel):
    id: int
    owner_id: int
    title: str
    description: Optional[str] = None
    license: Optional[str] = None
    price_cents: int
    trial_available: bool
    status: str
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

class MarketplaceOrderResponse(BaseModel):
    id: int
    buyer_id: int
    item_id: int
    status: str
    payment_intent_id: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)