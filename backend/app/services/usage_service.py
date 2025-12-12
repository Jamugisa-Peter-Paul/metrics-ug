from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import Optional, List

from app.models.usage import UsageEvent
from app.models.user import User
from app.core.config import settings

class UsageService:
    def __init__(self, db: AsyncSession):
        self.db = db

    def _price_cents(self, unit_type: str) -> int:
        if unit_type == "api_call":
            return settings.PRICE_API_CALL_CENTS
        if unit_type == "download_mb":
            return settings.PRICE_DOWNLOAD_MB_CENTS
        return 0

    async def record(self, user: User, *, dataset_id: Optional[int], api_key_id: Optional[int], endpoint: str, units: float, unit_type: str) -> UsageEvent:
        amount_cents = int(units * self._price_cents(unit_type))
        ev = UsageEvent(
            user_id=user.id,
            dataset_id=dataset_id,
            api_key_id=api_key_id,
            endpoint=endpoint,
            units=units,
            unit_type=unit_type,
            amount_cents=amount_cents,
        )
        self.db.add(ev)
        await self.db.flush()
        await self.db.commit()
        await self.db.refresh(ev)
        return ev

    async def list_for_user(self, user: User, limit: int = 100) -> List[UsageEvent]:
        stmt = select(UsageEvent).where(UsageEvent.user_id == user.id).order_by(UsageEvent.created_at.desc()).limit(limit)
        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def summarize_for_user(self, user: User) -> dict:
        stmt = select(
            UsageEvent.unit_type,
            func.sum(UsageEvent.units),
            func.sum(UsageEvent.amount_cents)
        ).where(UsageEvent.user_id == user.id).group_by(UsageEvent.unit_type)
        res = await self.db.execute(stmt)
        rows = res.all()
        total_units = sum(r[1] or 0 for r in rows)
        total_amount_cents = sum(r[2] or 0 for r in rows)
        unit_breakdown = {r[0]: float(r[1] or 0) for r in rows}
        amount_breakdown_cents = {r[0]: int(r[2] or 0) for r in rows}
        return {
            "total_units": float(total_units),
            "total_amount_cents": int(total_amount_cents),
            "unit_breakdown": unit_breakdown,
            "amount_breakdown_cents": amount_breakdown_cents,
        }