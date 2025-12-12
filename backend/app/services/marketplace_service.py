from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Optional, List
from app.models.marketplace import MarketplaceItem, MarketplaceOrder
from app.models.user import User

class MarketplaceService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_items(self, q: Optional[str] = None) -> List[MarketplaceItem]:
        stmt = select(MarketplaceItem).where(MarketplaceItem.status == "active")
        if q:
            stmt = stmt.where(MarketplaceItem.title.ilike(f"%{q}%"))
        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def create_item(self, owner: User, *, title: str, description: Optional[str], license: Optional[str], price_cents: int, trial_available: bool) -> MarketplaceItem:
        item = MarketplaceItem(
            owner_id=owner.id,
            title=title,
            description=description,
            license=license,
            price_cents=price_cents,
            trial_available=trial_available,
            status="active",
        )
        self.db.add(item)
        await self.db.flush()
        await self.db.commit()
        await self.db.refresh(item)
        return item

    async def get_item(self, item_id: int) -> Optional[MarketplaceItem]:
        res = await self.db.execute(select(MarketplaceItem).where(MarketplaceItem.id == item_id))
        return res.scalar_one_or_none()

    async def create_order(self, buyer: User, item: MarketplaceItem, payment_intent_id: Optional[str]) -> MarketplaceOrder:
        order = MarketplaceOrder(buyer_id=buyer.id, item_id=item.id, status="created", payment_intent_id=payment_intent_id)
        self.db.add(order)
        await self.db.flush()
        await self.db.commit()
        await self.db.refresh(order)
        return order

    async def list_orders_for_user(self, user: User) -> List[MarketplaceOrder]:
        res = await self.db.execute(select(MarketplaceOrder).where(MarketplaceOrder.buyer_id == user.id))
        return list(res.scalars().all())