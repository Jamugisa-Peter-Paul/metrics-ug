from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from app.models.analytics import AnalyticsEvent, UsageMetrics
from app.models.user import User

class AnalyticsService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def log_event(
        self,
        *,
        event_type: str,
        event_category: str,
        event_action: str,
        user: Optional[User],
        dataset_id: Optional[int],
        session_id: Optional[str],
        ip_address: Optional[str],
        user_agent: Optional[str],
        referer: Optional[str],
        properties: Optional[dict],
    ) -> AnalyticsEvent:
        ev = AnalyticsEvent(
            event_type=event_type,
            event_category=event_category,
            event_action=event_action,
            user_id=user.id if user else None,
            dataset_id=dataset_id,
            session_id=session_id,
            ip_address=ip_address,
            user_agent=user_agent,
            referer=referer,
            properties=properties or {},
        )
        self.db.add(ev)
        await self.db.flush()
        await self.db.commit()
        await self.db.refresh(ev)
        return ev

    async def add_metric(
        self,
        *,
        metric_name: str,
        metric_value: float,
        metric_unit: Optional[str],
        dataset_id: Optional[int],
        user_id: Optional[int],
        time_period: str,
        period_start,
        period_end,
        extra: Optional[dict],
    ) -> UsageMetrics:
        um = UsageMetrics(
            metric_name=metric_name,
            metric_value=metric_value,
            metric_unit=metric_unit,
            dataset_id=dataset_id,
            user_id=user_id,
            time_period=time_period,
            period_start=period_start,
            period_end=period_end,
            extra=extra or {},
        )
        self.db.add(um)
        await self.db.flush()
        await self.db.commit()
        await self.db.refresh(um)
        return um

    async def list_metrics(
        self,
        *,
        dataset_id: Optional[int] = None,
        metric_name: Optional[str] = None,
        limit: int = 100,
    ) -> List[UsageMetrics]:
        stmt = select(UsageMetrics)
        if dataset_id is not None:
            stmt = stmt.where(UsageMetrics.dataset_id == dataset_id)
        if metric_name is not None:
            stmt = stmt.where(UsageMetrics.metric_name == metric_name)
        stmt = stmt.order_by(UsageMetrics.period_start.desc()).limit(limit)
        res = await self.db.execute(stmt)
        return list(res.scalars().all())