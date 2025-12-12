from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, JSON, Float, Enum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum

from app.core.database import Base

class DatasetStatus(enum.Enum):
    DRAFT = "draft"
    PROCESSING = "processing"
    PUBLISHED = "published"
    ARCHIVED = "archived"
    ERROR = "error"

class AccessLevel(enum.Enum):
    PUBLIC = "public"
    RESTRICTED = "restricted"
    PRIVATE = "private"
    PREMIUM = "premium"

class Dataset(Base):
    __tablename__ = "datasets"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False, index=True)
    slug = Column(String(255), unique=True, index=True, nullable=False)
    description = Column(Text, nullable=False)

    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    access_level = Column(Enum(AccessLevel), default=AccessLevel.PUBLIC)
    status = Column(Enum(DatasetStatus), default=DatasetStatus.DRAFT)

    category = Column(String(100), nullable=False, index=True)
    tags = Column(JSON, default=list)
    source_url = Column(String(500), nullable=True)
    license = Column(String(100), default="CC-BY-4.0")

    file_path = Column(String(500), nullable=True)
    file_size = Column(Integer, nullable=True)
    file_format = Column(String(50), nullable=True)
    row_count = Column(Integer, nullable=True)
    column_count = Column(Integer, nullable=True)
    # Track current dataset version for quick access
    current_version = Column(Integer, default=0)

    has_geospatial = Column(Boolean, default=False)
    bbox_north = Column(Float, nullable=True)
    bbox_south = Column(Float, nullable=True)
    bbox_east = Column(Float, nullable=True)
    bbox_west = Column(Float, nullable=True)

    download_count = Column(Integer, default=0)
    view_count = Column(Integer, default=0)
    quality_score = Column(Float, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    published_at = Column(DateTime(timezone=True), nullable=True)

    owner = relationship("User", back_populates="datasets")
    metadata_entries = relationship("DatasetMetadata", back_populates="dataset", cascade="all, delete-orphan")
    access_grants = relationship("DatasetAccess", back_populates="dataset", cascade="all, delete-orphan")
    # Version history (ordered by version_number)
    versions = relationship("DatasetVersion", back_populates="dataset", cascade="all, delete-orphan", order_by="DatasetVersion.version_number")

class DatasetMetadata(Base):
    __tablename__ = "dataset_metadata"

    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id"), nullable=False)

    key = Column(String(100), nullable=False)
    value = Column(Text, nullable=True)
    data_type = Column(String(50), default="string")

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    dataset = relationship("Dataset", back_populates="metadata_entries")

class DatasetAccess(Base):
    __tablename__ = "dataset_access"

    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    access_type = Column(String(50), nullable=False)
    granted_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    granted_at = Column(DateTime(timezone=True), server_default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=True)

    dataset = relationship("Dataset", back_populates="access_grants")
    user = relationship("User", back_populates="dataset_access", foreign_keys=[user_id])
    granted_by_user = relationship("User", foreign_keys=[granted_by])

# New: DatasetVersion model
from sqlalchemy import UniqueConstraint

class DatasetVersion(Base):
    __tablename__ = "dataset_versions"

    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id"), nullable=False)
    version_number = Column(Integer, nullable=False)
    file_path = Column(String(500), nullable=False)
    file_size = Column(Integer, nullable=False)
    file_format = Column(String(50), nullable=True)
    checksum = Column(String(64), nullable=False)
    notes = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)

    __table_args__ = (
        UniqueConstraint("dataset_id", "version_number", name="uq_dataset_version"),
    )

    dataset = relationship("Dataset", back_populates="versions")
    # Optional: relationship to user who created the version
    # created_by_user = relationship("User")