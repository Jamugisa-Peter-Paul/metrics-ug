from fastapi import FastAPI, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import logging
import time
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import init_db, get_db, engine
from app.api.v1.api import api_router
from app.core.logging import configure_json_logging
from app.middleware.rate_limit import RateLimiter
from app.core.monitoring import observe_request
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from app.middleware.api_key import api_key_middleware

# Replace basic logging with JSON-structured logging
logger = configure_json_logging()

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Metrics.ug API")
    await init_db()
    yield
    try:
        await engine.dispose()
    except Exception as e:
        logger.error("engine_dispose_failed", extra={"extra": {"error": str(e)}})
    logger.info("Shutting down Metrics.ug API")

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Metrics.ug - National Data Platform API",
    version="1.0.0",
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url=f"{settings.API_V1_STR}/redoc",
    lifespan=lifespan,
)

# Security middleware
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.ALLOWED_HOSTS)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Instantiate rate limiter
app.state.rate_limiter = RateLimiter()

@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    client_ip = request.client.host if request.client else "unknown"
    key = f"{client_ip}"
    if not app.state.rate_limiter.allow(key, settings.RATE_LIMIT_PER_MINUTE):
        return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"})
    return await call_next(request)

# API key middleware (enforcement + usage recording)
@app.middleware("http")
async def api_key_mw(request: Request, call_next):
    return await api_key_middleware(request, call_next)

# Request timing + metrics middleware
@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time
    response.headers["X-Process-Time"] = str(duration)
    logger.info("request", extra={"extra": {
        "method": request.method,
        "path": request.url.path,
        "status": response.status_code,
        "duration_ms": round(duration * 1000, 3),
    }})
    try:
        observe_request(request.method, request.url.path, response.status_code, duration)
    except Exception:
        # Metrics should never crash the request
        pass
    return response

# Health check that verifies DB connectivity
@app.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    try:
        await db.execute(text("SELECT 1"))
        return {"status": "healthy", "database": "ok"}
    except Exception as e:
        logger.error("db_health_failed", extra={"extra": {"error": str(e)}})
        return JSONResponse(status_code=500, content={"status": "unhealthy", "error": str(e)})

# Prometheus metrics endpoint (non-versioned)
@app.get("/metrics")
async def metrics():
    return JSONResponse(content=generate_latest().decode("utf-8"), media_type=CONTENT_TYPE_LATEST)

# API v1
app.include_router(api_router, prefix=settings.API_V1_STR)