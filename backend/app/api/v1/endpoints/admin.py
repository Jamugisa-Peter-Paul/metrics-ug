from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.core.database import get_db
from app.api.deps import require_admin
from app.models.user import User, UserRole
from app.models.dataset import Dataset
from app.models.analytics import AnalyticsEvent, UsageMetrics

router = APIRouter()

@router.get("/users", summary="Admin: list users")
async def list_users(
    role: str | None = None,
    is_active: bool | None = None,
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    stmt = select(User)
    if role:
        try:
            r = UserRole[role.upper()] if role.upper() in UserRole.__members__ else None
            if r:
                stmt = stmt.where(User.role == r)
        except Exception:
            pass
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    res = await db.execute(stmt.order_by(User.created_at.desc()))
    return list(res.scalars().all())

@router.put("/users/{user_id}/role", summary="Admin: set user role")
async def set_user_role(
    user_id: int,
    role: str,
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    res = await db.execute(select(User).where(User.id == user_id))
    user = res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    try:
        new_role = UserRole[role.upper()]
    except KeyError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role")
    user.role = new_role
    await db.flush()
    await db.commit()
    await db.refresh(user)
    return {"id": user.id, "role": user.role.value}

@router.put("/users/{user_id}/status", summary="Admin: activate/deactivate user")
async def set_user_status(
    user_id: int,
    is_active: bool,
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    res = await db.execute(select(User).where(User.id == user_id))
    user = res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    user.is_active = is_active
    await db.flush()
    await db.commit()
    await db.refresh(user)
    return {"id": user.id, "is_active": user.is_active}

@router.get("/stats", summary="Admin: platform stats")
async def platform_stats(
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    users_count = (await db.execute(select(func.count(User.id)))).scalar_one()
    datasets_count = (await db.execute(select(func.count(Dataset.id)))).scalar_one()
    events_count = (await db.execute(select(func.count(AnalyticsEvent.id)))).scalar_one()
    usage_metrics_count = (await db.execute(select(func.count(UsageMetrics.id)))).scalar_one()
    storage_bytes = (await db.execute(select(func.coalesce(func.sum(Dataset.file_size), 0)))).scalar_one()
    return {
        "users": users_count,
        "datasets": datasets_count,
        "analytics_events": events_count,
        "usage_metrics": usage_metrics_count,
        "storage_bytes": int(storage_bytes),
    }