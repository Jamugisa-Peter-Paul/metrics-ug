# module: app.api.v1.endpoints.auth
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
import logging

from app.core.database import get_db
from app.schemas.auth import UserCreate, UserLogin, Token, TokenRefresh
from app.core.security import create_access_token, create_refresh_token
from app.services.user_service import UserService
from app.schemas.auth import ForgotPasswordRequest, ResetPasswordRequest
from app.core.security import decode_token, create_password_reset_token

router = APIRouter()
logger = logging.getLogger("metrics-api")


@router.post("/register", response_model=dict, summary="Register a new user")
async def register(user_in: UserCreate, db: AsyncSession = Depends(get_db)):
    service = UserService(db)
    logger.info("register_attempt", extra={"extra": {"email": user_in.email, "username": user_in.username}})
    exists_email = await service.get_by_email(user_in.email)
    if exists_email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")
    exists_username = await service.get_by_username(user_in.username)
    if exists_username:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already taken")
    try:
        user = await service.create_user(
            email=user_in.email,
            username=user_in.username,
            full_name=user_in.full_name,
            password=user_in.password,
        )
        # Auto-generate a default API key for the new user
        api_key, raw_key = await service.create_api_key(
            user,
            name="Default Key",
            rate_limit=1000,
            allowed_endpoints=None,
        )
    except IntegrityError as e:
        logger.error("register_integrity_error", extra={"extra": {
            "email": user_in.email,
            "username": user_in.username,
            "error": str(e),
            "error_type": type(e).__name__,
        }})
        # Handles race conditions/duplicates missed by pre-check
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email or username already exists")
    except Exception as e:
        logger.error("register_failed", extra={"extra": {
            "email": user_in.email,
            "username": user_in.username,
            "error": str(e),
            "error_type": type(e).__name__,
        }})
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Registration failed")
    return {
        "id": user.id,
        "email": user.email,
        "username": user.username,
        "api_key": raw_key,
        "key_prefix": api_key.key_prefix,
        "key_id": api_key.id,
    }


@router.post("/login", response_model=Token, summary="Login and receive tokens")
async def login(user_in: UserLogin, db: AsyncSession = Depends(get_db)):
    service = UserService(db)
    user = await service.authenticate(email=user_in.email, password=user_in.password)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    access = create_access_token(user.id)
    refresh = create_refresh_token(user.id)
    return Token(access_token=access, refresh_token=refresh, expires_in=60 * 60 * 8)


@router.post("/refresh", response_model=Token, summary="Refresh access token")
async def refresh_token(body: TokenRefresh, db: AsyncSession = Depends(get_db)):
    service = UserService(db)
    payload = decode_token(body.refresh_token)
    if not payload or "sub" not in payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    user_id = int(payload["sub"])
    user = await service.get_by_id(user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")

    access = create_access_token(user.id)
    refresh = create_refresh_token(user.id)
    return Token(access_token=access, refresh_token=refresh, expires_in=60 * 60 * 8)


@router.post("/forgot-password", summary="Request password reset")
async def forgot_password(body: ForgotPasswordRequest, db: AsyncSession = Depends(get_db)):
    service = UserService(db)
    user = await service.get_by_email(body.email)
    if user:
        token = create_password_reset_token(user.id)
        logger.info("password_reset_requested", extra={"email": body.email, "user_id": user.id, "token_preview": token[:12]})
    else:
        logger.info("password_reset_requested_unknown_email", extra={"email": body.email})
    return {"message": "Reset email sent"}


@router.post("/reset-password", summary="Reset password")
async def reset_password(body: ResetPasswordRequest, db: AsyncSession = Depends(get_db)):
    payload = decode_token(body.token)
    if not payload or payload.get("purpose") != "password_reset" or "sub" not in payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired reset token")
    user_id = int(payload["sub"])
    service = UserService(db)
    user = await service.get_by_id(user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found or inactive")

    await service.set_password(user, body.new_password)
    logger.info("password_reset_success", extra={"user_id": user.id})
    return {"message": "Password reset successful"}