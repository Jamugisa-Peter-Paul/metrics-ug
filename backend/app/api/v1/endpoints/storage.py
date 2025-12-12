from fastapi import APIRouter, Depends, HTTPException
from app.api.deps import get_current_user
from app.services.storage_service import StorageService
from app.core.config import settings

router = APIRouter()

@router.post("/upload-url", summary="Get presigned S3 upload URL")
async def upload_url(key: str, current_user=Depends(get_current_user)):
    if not settings.AWS_S3_BUCKET:
        raise HTTPException(status_code=500, detail="S3 not configured")
    s = StorageService()
    return {"url": s.presign_upload(key)}

@router.get("/download-url", summary="Get presigned S3 download URL")
async def download_url(key: str, current_user=Depends(get_current_user)):
    if not settings.AWS_S3_BUCKET:
        raise HTTPException(status_code=500, detail="S3 not configured")
    s = StorageService()
    return {"url": s.presign_download(key)}