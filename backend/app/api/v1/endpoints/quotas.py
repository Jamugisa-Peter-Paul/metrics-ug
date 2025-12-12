from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.database import get_db
from app.api.deps import require_admin
from app.models.quota import UserQuota

router = APIRouter()

@router.get("/{user_id}", summary="Admin: get user quotas")
async def get_quota(user_id: int, db: AsyncSession = Depends(get_db), _admin=Depends(require_admin)):
    res = await db.execute(select(UserQuota).where(UserQuota.user_id == user_id))
    q = res.scalar_one_or_none()
    if not q:
        q = UserQuota(user_id=user_id)
        db.add(q)
        await db.flush()
        await db.commit()
        await db.refresh(q)
    return q

@router.put("/{user_id}", summary="Admin: set user quotas")
async def set_quota(user_id: int, storage_mb: int, download_mb_per_month: int, api_calls_per_month: int, db: AsyncSession = Depends(get_db), _admin=Depends(require_admin)):
    res = await db.execute(select(UserQuota).where(UserQuota.user_id == user_id))
    q = res.scalar_one_or_none()
    if not q:
        q = UserQuota(user_id=user_id)
        db.add(q)
    q.storage_mb = storage_mb
    q.download_mb_per_month = download_mb_per_month
    q.api_calls_per_month = api_calls_per_month
    await db.flush()
    await db.commit()
    await db.refresh(q)
    return {"updated": True}