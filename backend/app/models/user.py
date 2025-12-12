from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, Enum, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum

from app.core.database import Base

class UserRole(enum.Enum):
    CITIZEN = "citizen"
    RESEARCHER = "researcher"
    ANALYST = "analyst"
    DEVELOPER = "developer"
    ADMIN = "admin"
    DATA_PROVIDER = "data_provider"

class UserPlan(enum.Enum):
    FREE = "free"
    PREMIUM = "premium"
    ENTERPRISE = "enterprise"

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    username = Column(String(100), unique=True, index=True, nullable=False)
    full_name = Column(String(255), nullable=False)
    hashed_password = Column(String(255), nullable=False)

    organization = Column(String(255), nullable=True)
    bio = Column(Text, nullable=True)
    website = Column(String(255), nullable=True)
    location = Column(String(255), nullable=True)

    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    # Ensure SQLAlchemy uses enum .value strings and matches existing PG types
    role = Column(
        Enum(
            UserRole,
            values_callable=lambda e: [m.value for m in e],
            name="userrole",
            validate_strings=True,
        ),
        default=UserRole.CITIZEN,
    )
    plan = Column(
        Enum(
            UserPlan,
            values_callable=lambda e: [m.value for m in e],
            name="userplan",
            validate_strings=True,
        ),
        default=UserPlan.FREE,
    )

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    last_login = Column(DateTime(timezone=True), nullable=True)

    datasets = relationship("Dataset", back_populates="owner")
    dataset_access = relationship("DatasetAccess", back_populates="user", foreign_keys="DatasetAccess.user_id")
    api_keys = relationship("APIKey", back_populates="user", cascade="all, delete-orphan")

class APIKey(Base):
    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(100), nullable=False)
    key_hash = Column(String(255), nullable=False, unique=True)
    key_prefix = Column(String(20), nullable=False)

    is_active = Column(Boolean, default=True)
    rate_limit = Column(Integer, default=1000)
    allowed_endpoints = Column(Text, nullable=True)

    total_requests = Column(Integer, default=0)
    last_used = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", back_populates="api_keys")