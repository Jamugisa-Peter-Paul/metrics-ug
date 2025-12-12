from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.api.deps import get_current_user_optional, require_admin
from app.schemas.analytics import AnalyticsEventCreate, AnalyticsEventResponse, UsageMetricCreate, UsageMetricResponse
from app.services.analytics_service import AnalyticsService

router = APIRouter()

@router.post("/events", response_model=AnalyticsEventResponse, summary="Log analytics event (public)")
async def log_event(
    body: AnalyticsEventCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user_optional),
):
    service = AnalyticsService(db)
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    ref = body.referer or request.headers.get("referer")
    ev = await service.log_event(
        event_type=body.event_type,
        event_category=body.event_category,
        event_action=body.event_action,
        user=current_user,
        dataset_id=body.dataset_id,
        session_id=body.session_id,
        ip_address=ip,
        user_agent=ua,
        referer=ref,
        properties=body.properties,
    )
    return ev

@router.post("/metrics", response_model=UsageMetricResponse, summary="Add usage metric (admin)")
async def add_metric(
    body: UsageMetricCreate,
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    service = AnalyticsService(db)
    metric = await service.add_metric(
        metric_name=body.metric_name,
        metric_value=body.metric_value,
        metric_unit=body.metric_unit,
        dataset_id=body.dataset_id,
        user_id=body.user_id,
        time_period=body.time_period,
        period_start=body.period_start,
        period_end=body.period_end,
        extra=body.extra,
    )
    return metric

@router.get("/metrics", response_model=list[UsageMetricResponse], summary="List usage metrics (admin)")
async def list_metrics(
    dataset_id: int | None = None,
    metric_name: str | None = None,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    service = AnalyticsService(db)
    metrics = await service.list_metrics(dataset_id=dataset_id, metric_name=metric_name, limit=limit)
    return metrics