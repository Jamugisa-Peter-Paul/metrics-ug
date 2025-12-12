from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List
from app.models.dataset import Dataset
from app.models.compliance import ComplianceViolation, LicenseTerm

class ComplianceService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def audit_datasets(self) -> List[ComplianceViolation]:
        res = await self.db.execute(select(Dataset))
        violations = []
        for ds in res.scalars().all():
            if not ds.license or ds.license.lower() not in ("cc-by-4.0", "cc0", "odbl", "custom"):
                v = ComplianceViolation(entity_type="dataset", entity_id=ds.id, issue="Unknown license")
                self.db.add(v)
                violations.append(v)
        await self.db.flush()
        await self.db.commit()
        return violations

    async def list_violations(self, limit: int = 100) -> List[ComplianceViolation]:
        res = await self.db.execute(select(ComplianceViolation).order_by(ComplianceViolation.created_at.desc()).limit(limit))
        return list(res.scalars().all())