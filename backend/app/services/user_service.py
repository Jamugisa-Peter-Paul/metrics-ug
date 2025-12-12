# class: UserService
from datetime import datetime
import secrets
import hashlib
from typing import Optional, List

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete

from app.models.user import User, APIKey
from app.models.user import UserPlan
from app.core.security import verify_password, hash_password

class UserService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_email(self, email: str) -> Optional[User]:
        stmt = select(User).where(User.email == email)
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    async def get_by_username(self, username: str) -> Optional[User]:
        stmt = select(User).where(User.username == username)
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    async def get_by_id(self, user_id: int) -> Optional[User]:
        stmt = select(User).where(User.id == user_id)
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    async def set_password(self, user: User, new_password: str) -> User:
        user.hashed_password = hash_password(new_password)
        await self.db.flush()
        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def create_user(self, *, email: str, username: str, full_name: str, password: str) -> User:
        import logging
        logger = logging.getLogger("metrics-api")
        try:
            hashed = hash_password(password)
        except Exception as e:
            logger.error("user_create_hash_failed", extra={"extra": {
                "email": email,
                "username": username,
                "error": str(e),
                "error_type": type(e).__name__,
            }})
            raise

        user = User(
            email=email,
            username=username,
            full_name=full_name,
            hashed_password=hashed,
            is_active=True,
            is_verified=False,
        )
        self.db.add(user)
        try:
            await self.db.flush()
            await self.db.commit()
            await self.db.refresh(user)
        except Exception as e:
            logger.error("user_create_commit_failed", extra={"extra": {
                "email": email,
                "username": username,
                "error": str(e),
                "error_type": type(e).__name__,
            }})
            # Propagate so the endpoint can return a proper 500
            raise
        return user

    async def authenticate(self, *, email: str, password: str) -> Optional[User]:
        user = await self.get_by_email(email)
        if not user:
            return None
        if not verify_password(password, user.hashed_password):
            return None
        user.last_login = datetime.utcnow()
        await self.db.flush()
        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def update_user(
        self,
        user: User,
        *,
        full_name: Optional[str] = None,
        organization: Optional[str] = None,
        bio: Optional[str] = None,
        website: Optional[str] = None,
        location: Optional[str] = None,
    ) -> User:
        if full_name is not None:
            user.full_name = full_name
        if organization is not None:
            user.organization = organization
        if bio is not None:
            user.bio = bio
        if website is not None:
            user.website = website
        if location is not None:
            user.location = location
        await self.db.flush()
        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def create_api_key(
        self,
        user: User,
        *,
        name: str,
        rate_limit: int = 1000,
        allowed_endpoints: Optional[List[str]] = None,
    ) -> tuple[APIKey, str]:
        raw_key = secrets.token_urlsafe(32)
        key_prefix = raw_key[:12]
        key_hash = hashlib.sha256(raw_key.encode()).hexdigest()

        api_key = APIKey(
            user_id=user.id,
            name=name,
            key_hash=key_hash,
            key_prefix=key_prefix,
            is_active=True,
            rate_limit=rate_limit,
            allowed_endpoints=",".join(allowed_endpoints) if allowed_endpoints else None,
            total_requests=0,
        )
        self.db.add(api_key)
        await self.db.flush()
        await self.db.commit()
        await self.db.refresh(api_key)
        return api_key, raw_key

    async def list_api_keys(self, user: User) -> List[APIKey]:
        stmt = select(APIKey).where(APIKey.user_id == user.id)
        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def revoke_api_key(self, user: User, key_id: int) -> bool:
        stmt = select(APIKey).where(APIKey.id == key_id, APIKey.user_id == user.id)
        res = await self.db.execute(stmt)
        api_key = res.scalar_one_or_none()
        if not api_key:
            return False
        api_key.is_active = False
        await self.db.flush()
        await self.db.commit()
        return True

    async def set_plan_by_email(self, email: str, plan: UserPlan) -> bool:
        stmt = select(User).where(User.email == email)
        res = await self.db.execute(stmt)
        user = res.scalar_one_or_none()
        if not user:
            return False
        user.plan = plan
        await self.db.flush()
        await self.db.commit()
        return True