from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.schemas.user import UserResponse, UserUpdate, APIKeyCreate, APIKeyResponse, APIKeyCreated
from app.services.user_service import UserService
from app.models.user import APIKey

router = APIRouter()


@router.get("/me", response_model=UserResponse, summary="Get current user profile")
async def get_me(current_user=Depends(get_current_user)):
    return current_user


@router.put("/me", response_model=UserResponse, summary="Update current user profile")
async def update_me(
    user_in: UserUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    service = UserService(db)
    updated = await service.update_user(
        current_user,
        full_name=user_in.full_name,
        organization=user_in.organization,
        bio=user_in.bio,
        website=user_in.website,
        location=user_in.location,
    )
    return updated


@router.post("/api-keys", response_model=APIKeyCreated, summary="Create an API key")
async def create_api_key(
    body: APIKeyCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    service = UserService(db)

    # Normalize allowed_endpoints to a list
    if isinstance(body.allowed_endpoints, list):
        allowed_list = body.allowed_endpoints
    elif isinstance(body.allowed_endpoints, str) and body.allowed_endpoints.strip():
        allowed_list = [e.strip() for e in body.allowed_endpoints.split(",") if e.strip()]
    else:
        allowed_list = None

    api_key, raw_key = await service.create_api_key(
        current_user,
        name=body.name,
        rate_limit=body.rate_limit or 1000,
        allowed_endpoints=allowed_list,
    )
    return APIKeyCreated(api_key=raw_key, key_prefix=api_key.key_prefix, key_id=api_key.id)


@router.get("/api-keys", response_model=list[APIKeyResponse], summary="List API keys")
async def list_api_keys(
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    service = UserService(db)
    keys = await service.list_api_keys(current_user)
    return keys


@router.delete("/api-keys/{key_id}", response_model=dict, summary="Revoke an API key")
async def revoke_api_key(
    key_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    service = UserService(db)
    ok = await service.revoke_api_key(current_user, key_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")
    return {"revoked": True}