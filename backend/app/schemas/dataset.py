from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, ConfigDict
from app.models.dataset import AccessLevel

class DatasetBase(BaseModel):
    title: str
    slug: Optional[str] = None
    description: Optional[str] = None
    category: str
    tags: Optional[List[str]] = None
    source_url: Optional[str] = None
    license: Optional[str] = "CC-BY-4.0"
    access_level: AccessLevel = AccessLevel.PUBLIC

class DatasetCreate(DatasetBase):
    pass

class DatasetUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    tags: Optional[List[str]] = None
    source_url: Optional[str] = None
    license: Optional[str] = None
    access_level: Optional[AccessLevel] = None

class DatasetResponse(BaseModel):
    id: int
    title: str
    slug: str
    description: str
    category: str
    tags: Optional[List[str]] = None
    source_url: Optional[str] = None
    license: Optional[str] = None
    access_level: AccessLevel
    status: str
    owner_id: int
    file_path: Optional[str] = None
    file_size: Optional[int] = None
    file_format: Optional[str] = None
    download_count: int
    view_count: int
    quality_score: Optional[float] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    published_at: Optional[datetime] = None
    # New: current_version number
    current_version: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)

class DatasetAccessGrantCreate(BaseModel):
    user_id: int
    access_type: str
    expires_at: Optional[datetime] = None

class DatasetAccessResponse(BaseModel):
    id: int
    dataset_id: int
    user_id: int
    access_type: str
    granted_by: Optional[int] = None
    granted_at: datetime
    expires_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

# New: DatasetVersion schemas
class DatasetVersionResponse(BaseModel):
    id: int
    dataset_id: int
    version_number: int
    file_path: str
    file_size: int
    file_format: Optional[str] = None
    checksum: str
    notes: Optional[str] = None
    created_at: datetime
    created_by: int

    model_config = ConfigDict(from_attributes=True)

class DatasetVersionCreate(BaseModel):
    notes: Optional[str] = None