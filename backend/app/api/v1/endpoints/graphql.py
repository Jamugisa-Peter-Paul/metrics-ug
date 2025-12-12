from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.database import get_db
import graphene

router = APIRouter()

class DatasetType(graphene.ObjectType):
    id = graphene.Int()
    title = graphene.String()
    slug = graphene.String()

class MarketplaceItemType(graphene.ObjectType):
    id = graphene.Int()
    title = graphene.String()
    price_cents = graphene.Int()

class Query(graphene.ObjectType):
    datasets = graphene.List(DatasetType, q=graphene.String())
    marketplace_items = graphene.List(MarketplaceItemType, q=graphene.String())

    async def resolve_datasets(self, info, q=None):
        db: AsyncSession = info.context["db"]
        from app.models.dataset import Dataset
        stmt = select(Dataset)
        if q:
            from sqlalchemy import func
            stmt = stmt.where(func.lower(Dataset.title).like(f"%{q.lower()}%"))
        res = await db.execute(stmt)
        return [{"id": d.id, "title": d.title, "slug": d.slug} for d in res.scalars().all()]

    async def resolve_marketplace_items(self, info, q=None):
        db: AsyncSession = info.context["db"]
        from app.models.marketplace import MarketplaceItem
        stmt = select(MarketplaceItem).where(MarketplaceItem.status == "active")
        if q:
            stmt = stmt.where(MarketplaceItem.title.ilike(f"%{q}%"))
        res = await db.execute(stmt)
        return [{"id": i.id, "title": i.title, "price_cents": i.price_cents} for i in res.scalars().all()]

schema = graphene.Schema(query=Query)

@router.post("/", summary="GraphQL endpoint")
async def graphql(body: dict, db: AsyncSession = Depends(get_db)):
    query = body.get("query")
    variables = body.get("variables")
    result = await schema.execute_async(query, variable_values=variables, context_value={"db": db})
    return result.to_dict()