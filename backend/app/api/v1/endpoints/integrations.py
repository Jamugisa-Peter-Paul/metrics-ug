from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.database import get_db
from app.api.deps import get_current_user
from app.models.integration import WebhookSubscription

router = APIRouter()

@router.post("/webhooks", summary="Register webhook")
async def register_webhook(url: str, event_types: str, secret: str | None = None, db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)):
    sub = WebhookSubscription(created_by=current_user.id, url=url, event_types=event_types, secret=secret)
    db.add(sub)
    await db.flush()
    await db.commit()
    await db.refresh(sub)
    return {"id": sub.id}

@router.get("/webhooks/{id}", summary="Get webhook")
async def get_webhook(id: int, db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)):
    res = await db.execute(select(WebhookSubscription).where(WebhookSubscription.id == id, WebhookSubscription.created_by == current_user.id))
    sub = res.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Not found")
    return sub

@router.delete("/webhooks/{id}", summary="Delete webhook")
async def delete_webhook(id: int, db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)):
    res = await db.execute(select(WebhookSubscription).where(WebhookSubscription.id == id, WebhookSubscription.created_by == current_user.id))
    sub = res.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Not found")
    await db.delete(sub)
    await db.commit()
    return {"deleted": True}

@router.post("/test-webhook", summary="Test webhook (dry-run)")
async def test_webhook(url: str, event_type: str = "test.event", db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)):
    # Stub: Return payload instead of performing network call
    payload = {"event": event_type, "user_id": current_user.id}
    return {"url": url, "payload": payload, "note": "Dry run; implement httpx post if needed"}