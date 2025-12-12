from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, EmailStr
from pydantic import ConfigDict

from app.models.user import UserRole
from app.models.user import UserPlan


class UserBase(BaseModel):
    email: EmailStr
    username: str
    full_name: str
    organization: Optional[str] = None
    bio: Optional[str] = None
    website: Optional[str] = None
    location: Optional[str] = None


class UserResponse(UserBase):
    id: int
    is_active: bool
    is_verified: bool
    role: UserRole
    plan: UserPlan
    created_at: datetime
    last_login: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    organization: Optional[str] = None
    bio: Optional[str] = None
    website: Optional[str] = None
    location: Optional[str] = None


class APIKeyCreate(BaseModel):
    name: str
    rate_limit: Optional[int] = 1000
    allowed_endpoints: Optional[List[str] | str] = None


class APIKeyResponse(BaseModel):
    id: int
    name: str
    key_prefix: str
    is_active: bool
    rate_limit: int
    total_requests: int
    last_used: Optional[datetime] = None
    created_at: datetime
    expires_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class APIKeyCreated(BaseModel):
    api_key: str
    key_prefix: str
    key_id: int