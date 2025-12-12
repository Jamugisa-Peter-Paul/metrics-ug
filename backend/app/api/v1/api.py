from fastapi import APIRouter
from app.api.v1.endpoints import health, auth, users
from app.api.v1.endpoints import datasets, analytics
from app.api.v1.endpoints import admin
from app.api.v1.endpoints import billing, stripe as stripe_ep
from app.api.v1.endpoints import ws as ws_ep
from app.api.v1.endpoints import usage, marketplace, compliance, integrations, graphql as graphql_ep, sparql as sparql_ep, storage, keys, quotas
from app.api.v1.endpoints import ml
from app.api.v1.endpoints import deduplication, geospatial, collaboration, visualization

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(datasets.router, prefix="/datasets", tags=["datasets"])
api_router.include_router(analytics.router, prefix="/analytics", tags=["analytics"])
api_router.include_router(admin.router, prefix="/admin", tags=["admin"])
api_router.include_router(billing.router, prefix="/billing", tags=["billing"])
api_router.include_router(stripe_ep.router, prefix="/stripe", tags=["stripe"])
api_router.include_router(usage.router, prefix="/billing/usage", tags=["billing"])
api_router.include_router(marketplace.router, prefix="/marketplace", tags=["marketplace"])
api_router.include_router(compliance.router, prefix="/admin/compliance", tags=["admin"])
api_router.include_router(integrations.router, prefix="/integrations", tags=["integrations"])
api_router.include_router(ml.router, prefix="/ml", tags=["ml"])
api_router.include_router(graphql_ep.router, prefix="/graphql", tags=["graphql"])
api_router.include_router(sparql_ep.router, prefix="/sparql", tags=["sparql"])
api_router.include_router(storage.router, prefix="/storage", tags=["storage"])
api_router.include_router(keys.router, prefix="/admin/keys", tags=["admin"])
api_router.include_router(quotas.router, prefix="/admin/quotas", tags=["admin"])
api_router.include_router(ws_ep.router, prefix="/ws", tags=["ws"])
api_router.include_router(deduplication.router, prefix="/deduplication", tags=["deduplication"])
api_router.include_router(geospatial.router, prefix="/geospatial", tags=["geospatial"])
api_router.include_router(collaboration.router, prefix="/collaboration", tags=["collaboration"])
api_router.include_router(visualization.router, prefix="/visualization", tags=["visualization"])