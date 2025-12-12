from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.api.deps import require_admin
from app.services.compliance_service import ComplianceService

router = APIRouter()

@router.get("/violations", summary="Admin: list compliance violations")
async def violations(limit: int = 100, db: AsyncSession = Depends(get_db), _admin=Depends(require_admin)):
    svc = ComplianceService(db)
    return await svc.list_violations(limit=limit)

@router.post("/audit", summary="Admin: run compliance audit")
async def run_audit(db: AsyncSession = Depends(get_db), _admin=Depends(require_admin)):
    svc = ComplianceService(db)
    return await svc.audit_datasets()