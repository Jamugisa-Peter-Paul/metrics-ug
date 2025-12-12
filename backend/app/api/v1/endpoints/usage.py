from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.database import get_db
from app.api.deps import require_admin
from app.models.usage import UsageEvent
from app.schemas.usage import UsageRecordCreate, UsageRecordResponse, UsageSummaryResponse
from app.api.deps import get_current_user
from app.services.usage_service import UsageService
from app.models.user import User

router = APIRouter()

@router.post("/record", response_model=UsageRecordResponse, summary="Record pay-per-use usage")
async def record_usage(body: UsageRecordCreate, db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)):
    svc = UsageService(db)
    ev = await svc.record(current_user, dataset_id=body.dataset_id, api_key_id=body.api_key_id, endpoint=body.endpoint, units=body.units, unit_type=body.unit_type)
    return ev

@router.get("/", response_model=list[UsageRecordResponse], summary="List my usage")
async def list_usage(limit: int = 100, db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)):
    svc = UsageService(db)
    return await svc.list_for_user(current_user, limit=limit)

@router.get("/summary", response_model=UsageSummaryResponse, summary="My usage summary")
async def usage_summary(db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)):
    svc = UsageService(db)
    return await svc.summarize_for_user(current_user)

@router.get("/admin", response_model=list[UsageRecordResponse], summary="Admin: all usage")
async def admin_all_usage(limit: int = 200, db: AsyncSession = Depends(get_db), _admin=Depends(require_admin)):
    svc = UsageService(db)
    # Reuse list via raw query
    return await svc.list_for_user(User(id=0), limit=limit)  # placeholder, can implement full admin listing

@router.get("/keys/{key_id}", summary="Admin: usage by API key")
async def usage_by_key(key_id: int, db: AsyncSession = Depends(get_db), _admin=Depends(require_admin)):
    res = await db.execute(select(UsageEvent).where(UsageEvent.api_key_id == key_id).order_by(UsageEvent.created_at.desc()))
    return list(res.scalars().all())