import hashlib
from datetime import datetime, timezone
from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import select, func
from app.core.database import AsyncSessionLocal
from app.models.user import APIKey, User
from app.models.quota import UserQuota
from app.models.usage import UsageEvent
from app.services.usage_service import UsageService
from app.core.security import decode_token

# Paths requiring API key in general (analytics stays protected)
PROTECTED_PREFIXES = [
    "/api/v1/datasets/",
    "/api/v1/analytics/",
]

# Helper: define when a key is required based on method and path
def requires_key(method: str, path: str) -> bool:
    # Always require for analytics endpoints
    if path.startswith("/api/v1/analytics/"):
        return True
    # Dataset endpoints:
    # - Require for writes (POST/PUT/DELETE)
    # - Require for GET downloads (paths containing '/download')
    # - Allow read-only GETs without a key: list, detail, versions, previews
    if path.startswith("/api/v1/datasets/"):
        if method in ("POST", "PUT", "DELETE"):
            return True
        if method == "GET" and "/download" in path:
            return True
        return False
    return False

async def api_key_middleware(request: Request, call_next):
    path = request.url.path
    method = request.method.upper()
    # Header or query param fallback for browser downloads
    api_key_raw = request.headers.get("x-api-key") or request.query_params.get("x_api_key")
    auth_header = request.headers.get("authorization") or request.headers.get("Authorization")

    # Always allow CORS preflight to pass through
    if method == "OPTIONS":
        return await call_next(request)

    # Enforce only when the path/method requires a key
    if requires_key(request.method, path) and not api_key_raw and not auth_header:
        return JSONResponse(status_code=401, content={"detail": "API key or bearer token required"})

    # If no API key but bearer token exists, validate bearer and enforce per-user quota
    if not api_key_raw and auth_header:
        if not auth_header.lower().startswith("bearer "):
            return JSONResponse(status_code=401, content={"detail": "Invalid authorization header"})
        token = auth_header.split(" ", 1)[1].strip()
        payload = decode_token(token)
        if not payload or "sub" not in payload:
            return JSONResponse(status_code=401, content={"detail": "Invalid or expired token"})
        user_id = int(payload["sub"])
        async with AsyncSessionLocal() as db:
            user_res = await db.execute(select(User).where(User.id == user_id))
            user = user_res.scalar_one_or_none()
            if not user or not getattr(user, "is_active", True):
                return JSONResponse(status_code=401, content={"detail": "User not found or inactive"})

            # Premium/enterprise users have unlimited API calls
            plan = getattr(user, "plan", None)
            if plan and str(plan).lower().endswith("premium") or (plan and str(plan).lower().endswith("enterprise")):
                # Still record usage for analytics
                try:
                    svc = UsageService(db)
                    await svc.record(user, dataset_id=None, api_key_id=None, endpoint=path, units=1.0, unit_type="api_call")
                except Exception:
                    pass
                return await call_next(request)

            # Enforce monthly API calls quota for non-premium plans
            # Establish current month window
            now = datetime.now(timezone.utc)
            start_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            total_calls_stmt = select(func.coalesce(func.sum(UsageEvent.units), 0)).where(
                UsageEvent.user_id == user.id,
                UsageEvent.unit_type == "api_call",
                UsageEvent.created_at >= start_month,
            )
            total_calls_res = await db.execute(total_calls_stmt)
            total_calls = float(total_calls_res.scalar_one() or 0)

            # Fetch or create user quota
            q_res = await db.execute(select(UserQuota).where(UserQuota.user_id == user.id))
            quota = q_res.scalar_one_or_none()
            if not quota:
                quota = UserQuota(user_id=user.id)
                db.add(quota)
                await db.flush()
                await db.commit()
                await db.refresh(quota)

            limit = int(getattr(quota, "api_calls_per_month", 100000))
            if total_calls >= limit:
                return JSONResponse(status_code=402, content={"detail": "API quota exceeded. Upgrade to premium or enterprise for unlimited tokens."})

            # Record usage and proceed
            try:
                svc = UsageService(db)
                await svc.record(user, dataset_id=None, api_key_id=None, endpoint=path, units=1.0, unit_type="api_call")
            except Exception:
                pass
        return await call_next(request)

    # If neither api key nor bearer is present and endpoint doesn't require a key, proceed
    if not api_key_raw and not auth_header:
        return await call_next(request)

    # At this point we have an API key; validate and apply limits
    key_hash = hashlib.sha256(api_key_raw.encode()).hexdigest()
    async with AsyncSessionLocal() as db:
        res = await db.execute(select(APIKey).where(APIKey.key_hash == key_hash, APIKey.is_active == True))
        api_key = res.scalar_one_or_none()
        if not api_key:
            return JSONResponse(status_code=401, content={"detail": "Invalid API key"})

        # Per-key rate limiting
        limiter = request.app.state.rate_limiter
        rl_key = f"api_key:{api_key.id}"
        if not limiter.allow(rl_key, api_key.rate_limit or 1000):
            return JSONResponse(status_code=429, content={"detail": "API key rate limit exceeded"})

        # Endpoint restrictions
        if api_key.allowed_endpoints:
            allowed = {e.strip() for e in api_key.allowed_endpoints.split(",") if e.strip()}
            if allowed and not any(path.startswith(e) for e in allowed):
                return JSONResponse(status_code=403, content={"detail": "API key not allowed for endpoint"})

        # Check per-user plan quota as well (API key holders)
        user_res = await db.execute(select(User).where(User.id == api_key.user_id))
        user = user_res.scalar_one_or_none()
        if user:
            plan = getattr(user, "plan", None)
            if not (plan and (str(plan).lower().endswith("premium") or str(plan).lower().endswith("enterprise"))):
                now = datetime.now(timezone.utc)
                start_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                total_calls_stmt = select(func.coalesce(func.sum(UsageEvent.units), 0)).where(
                    UsageEvent.user_id == user.id,
                    UsageEvent.unit_type == "api_call",
                    UsageEvent.created_at >= start_month,
                )
                total_calls_res = await db.execute(total_calls_stmt)
                total_calls = float(total_calls_res.scalar_one() or 0)

                q_res = await db.execute(select(UserQuota).where(UserQuota.user_id == user.id))
                quota = q_res.scalar_one_or_none()
                if not quota:
                    quota = UserQuota(user_id=user.id)
                    db.add(quota)
                    await db.flush()
                    await db.commit()
                    await db.refresh(quota)

                limit = int(getattr(quota, "api_calls_per_month", 100000))
                if total_calls >= limit:
                    return JSONResponse(status_code=402, content={"detail": "API quota exceeded. Upgrade to premium or enterprise for unlimited tokens."})

        # Update key stats; record API-call usage
        api_key.total_requests = (api_key.total_requests or 0) + 1
        api_key.last_used = datetime.utcnow()
        await db.flush()
        try:
            svc = UsageService(db)
            # Use a lightweight User object for id reference
            user = User(id=api_key.user_id)
            await svc.record(user, dataset_id=None, api_key_id=api_key.id, endpoint=path, units=1.0, unit_type="api_call")
        except Exception:
            # Usage should not block the request
            pass
        await db.commit()

    return await call_next(request)