from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.api.deps import get_current_user
from app.schemas.marketplace import MarketplaceItemCreate, MarketplaceItemResponse, MarketplaceOrderResponse
from app.services.marketplace_service import MarketplaceService
from app.core.config import settings
import stripe

router = APIRouter()

@router.get("/models", response_model=list[MarketplaceItemResponse], summary="List marketplace models")
async def list_items(q: str | None = None, db: AsyncSession = Depends(get_db)):
    svc = MarketplaceService(db)
    return await svc.list_items(q=q)

@router.post("/models", response_model=MarketplaceItemResponse, summary="Create marketplace listing")
async def create_item(body: MarketplaceItemCreate, db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)):
    svc = MarketplaceService(db)
    return await svc.create_item(current_user, title=body.title, description=body.description, license=body.license, price_cents=body.price_cents, trial_available=body.trial_available)

@router.get("/models/{item_id}", response_model=MarketplaceItemResponse, summary="Get listing details")
async def get_item(item_id: int, db: AsyncSession = Depends(get_db)):
    svc = MarketplaceService(db)
    item = await svc.get_item(item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    return item

@router.post("/models/{item_id}/purchase", response_model=MarketplaceOrderResponse, summary="Purchase listing")
async def purchase_item(item_id: int, db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)):
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Stripe not configured")
    stripe.api_key = settings.STRIPE_SECRET_KEY
    svc = MarketplaceService(db)
    item = await svc.get_item(item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    customers = stripe.Customer.list(email=current_user.email, limit=1)
    customer = customers.data[0] if customers.data else stripe.Customer.create(email=current_user.email)
    intent = stripe.PaymentIntent.create(
        amount=item.price_cents,
        currency=settings.CURRENCY,
        customer=customer.id,
        description=f"Marketplace purchase: {item.title}",
        automatic_payment_methods={"enabled": True},
    )
    order = await svc.create_order(current_user, item, payment_intent_id=intent["id"])
    return order

@router.get("/orders", response_model=list[MarketplaceOrderResponse], summary="List my marketplace orders")
async def my_orders(db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)):
    svc = MarketplaceService(db)
    return await svc.list_orders_for_user(current_user)