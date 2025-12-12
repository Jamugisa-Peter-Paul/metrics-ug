from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from app.api.deps import get_current_user
from app.core.config import settings
import stripe

router = APIRouter()

class CheckoutRequest(BaseModel):
    plan: str  # "premium" or "enterprise"

@router.post("/checkout", summary="Create Stripe Checkout Session")
async def create_checkout(body: CheckoutRequest, current_user=Depends(get_current_user)):
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Stripe not configured")
    stripe.api_key = settings.STRIPE_SECRET_KEY

    price_map = {
        "premium": settings.STRIPE_PRICE_PREMIUM,
        "enterprise": settings.STRIPE_PRICE_ENTERPRISE,
    }
    price_id = price_map.get(body.plan)
    if not price_id:
        raise HTTPException(status_code=400, detail="Invalid plan")

    session = stripe.checkout.Session.create(
        mode="subscription",
        line_items=[{"price": price_id, "quantity": 1}],
        success_url=settings.STRIPE_SUCCESS_URL + "?session_id={CHECKOUT_SESSION_ID}",
        cancel_url=settings.STRIPE_CANCEL_URL,
        client_reference_id=str(current_user.id),
        customer_email=current_user.email,
    )
    return {"url": session.url}

@router.post("/portal", summary="Create Stripe Billing Portal Session")
async def create_portal(current_user=Depends(get_current_user)):
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Stripe not configured")
    stripe.api_key = settings.STRIPE_SECRET_KEY

    customers = stripe.Customer.list(email=current_user.email, limit=1)
    customer = customers.data[0] if customers.data else stripe.Customer.create(email=current_user.email)
    portal = stripe.billing_portal.Session.create(
        customer=customer.id,
        return_url=settings.STRIPE_SUCCESS_URL,
    )
    return {"url": portal.url}

class ChargeRequest(BaseModel):
    amount_cents: int
    description: str

@router.post("/charge", summary="Create one-off pay-per-use charge")
async def create_charge(body: ChargeRequest, current_user=Depends(get_current_user)):
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Stripe not configured")
    stripe.api_key = settings.STRIPE_SECRET_KEY
    customers = stripe.Customer.list(email=current_user.email, limit=1)
    customer = customers.data[0] if customers.data else stripe.Customer.create(email=current_user.email)
    intent = stripe.PaymentIntent.create(
        amount=body.amount_cents,
        currency=settings.CURRENCY,
        customer=customer.id,
        description=body.description,
        automatic_payment_methods={"enabled": True},
    )
    return {"payment_intent_id": intent["id"], "client_secret": intent["client_secret"]}

@router.get("/invoices", summary="List user invoices")
async def list_invoices(current_user=Depends(get_current_user)):
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Stripe not configured")
    stripe.api_key = settings.STRIPE_SECRET_KEY
    customers = stripe.Customer.list(email=current_user.email, limit=1)
    customer = customers.data[0] if customers.data else None
    if not customer:
        return []
    invoices = stripe.Invoice.list(customer=customer.id, limit=20)
    return [
        {
            "id": inv["id"],
            "status": inv["status"],
            "amount_due": inv["amount_due"],
            "amount_paid": inv["amount_paid"],
            "currency": inv["currency"],
            "created": inv["created"],
            "hosted_invoice_url": inv.get("hosted_invoice_url"),
        }
        for inv in invoices["data"]
    ]

@router.get("/prices", summary="Get pay-per-use prices")
async def get_prices():
    return {
        "api_call_cents": settings.PRICE_API_CALL_CENTS,
        "download_mb_cents": settings.PRICE_DOWNLOAD_MB_CENTS,
        "currency": settings.CURRENCY,
    }