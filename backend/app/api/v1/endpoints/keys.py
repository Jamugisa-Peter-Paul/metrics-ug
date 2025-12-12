from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.database import get_db
from app.api.deps import require_admin
from app.models.user import APIKey

router = APIRouter()

@router.put("/{key_id}/limits", summary="Admin: update API key limits")
async def update_key_limits(key_id: int, rate_limit: int, allowed_endpoints: str | None = None, db: AsyncSession = Depends(get_db), _admin=Depends(require_admin)):
    res = await db.execute(select(APIKey).where(APIKey.id == key_id))
    key = res.scalar_one_or_none()
    if not key:
        raise HTTPException(status_code=404, detail="API key not found")
    key.rate_limit = rate_limit
    key.allowed_endpoints = allowed_endpoints
    await db.flush()
    await db.commit()
    await db.refresh(key)
    return {"updated": True, "key_id": key.id}