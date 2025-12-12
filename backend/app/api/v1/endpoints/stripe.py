from fastapi import APIRouter, Request, HTTPException, Depends
from app.core.config import settings
from app.services.user_service import UserService
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.models.user import UserPlan
import stripe

router = APIRouter()

@router.post("/webhook", summary="Stripe webhook")
async def stripe_webhook(request: Request, db: AsyncSession = Depends(get_db)):
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")
    if not settings.STRIPE_WEBHOOK_SECRET:
        raise HTTPException(status_code=500, detail="Webhook not configured")
    stripe.api_key = settings.STRIPE_SECRET_KEY

    try:
        event = stripe.Webhook.construct_event(
            payload=payload, sig_header=sig_header, secret=settings.STRIPE_WEBHOOK_SECRET
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid payload: {e}")

    svc = UserService(db)
    price_to_plan = {
        settings.STRIPE_PRICE_PREMIUM: UserPlan.PREMIUM,
        settings.STRIPE_PRICE_ENTERPRISE: UserPlan.ENTERPRISE,
    }

    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        session_full = stripe.checkout.Session.retrieve(session["id"], expand=["line_items"])
        price_id = session_full["line_items"]["data"][0]["price"]["id"]
        plan = price_to_plan.get(price_id, UserPlan.FREE)
        email = session.get("customer_details", {}).get("email") or session.get("customer_email")
        if email:
            await svc.set_plan_by_email(email, plan)
        return {"received": True}

    if event["type"] in ["customer.subscription.created", "customer.subscription.updated"]:
        sub = event["data"]["object"]
        status = sub.get("status")
        items = sub.get("items", {}).get("data", [])
        price_id = items[0]["price"]["id"] if items else None
        plan = price_to_plan.get(price_id, UserPlan.FREE) if status == "active" else UserPlan.FREE
        customer_id = sub.get("customer")
        email = None
        if customer_id:
            cust = stripe.Customer.retrieve(customer_id)
            email = cust.get("email")
        if email:
            await svc.set_plan_by_email(email, plan)
        return {"received": True}

    if event["type"] == "customer.subscription.deleted":
        sub = event["data"]["object"]
        customer_id = sub.get("customer")
        email = None
        if customer_id:
            cust = stripe.Customer.retrieve(customer_id)
            email = cust.get("email")
        if email:
            await svc.set_plan_by_email(email, UserPlan.FREE)
        return {"received": True}

    return {"received": True}