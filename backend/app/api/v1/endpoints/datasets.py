# functions updated: upload_new_dataset, create_dataset (role-gated)
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.database import get_db
from app.api.deps import get_current_user, get_current_user_optional
from app.schemas.dataset import DatasetCreate, DatasetUpdate, DatasetResponse, DatasetAccessGrantCreate, DatasetAccessResponse
from app.services.dataset_service import DatasetService
from app.models.dataset import Dataset
from fastapi import Form
import json
from app.models.dataset import AccessLevel
from fastapi.responses import FileResponse
import os
from pathlib import Path
from app.api.deps import require_any_roles
from app.models.user import UserRole
from app.core.monitoring import inc_dataset_download
# New: import version schemas
from app.schemas.dataset import DatasetVersionResponse
# New: streaming response for previews
from fastapi.responses import StreamingResponse
# New: usage recording
from fastapi import Request
from app.services.usage_service import UsageService
from fastapi import Header

router = APIRouter()

@router.get("/", response_model=list[DatasetResponse], summary="List accessible datasets")
async def list_datasets(
    page: int = 1,
    page_size: int = 20,
    q: str | None = None,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user_optional),
):
    service = DatasetService(db)
    datasets = await service.list_accessible(current_user, page=page, page_size=page_size, q=q)
    return datasets

@router.get("/{dataset_id}", response_model=DatasetResponse, summary="Get dataset")
async def get_dataset(
    dataset_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user_optional),
):
    service = DatasetService(db)
    ds = await service.get_access_checked(dataset_id, current_user)
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found or not accessible")
    return ds

@router.post("/", response_model=DatasetResponse, summary="Create dataset")
async def create_dataset(
    body: DatasetCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_any_roles([UserRole.RESEARCHER, UserRole.ANALYST, UserRole.DEVELOPER, UserRole.ADMIN])),
    x_api_key: str | None = Header(None),
):
    service = DatasetService(db)
    try:
        ds = await service.create(
            current_user,
            title=body.title,
            slug=body.slug,
            description=body.description,
            category=body.category,
            tags=body.tags,
            source_url=body.source_url,
            license=body.license,
            access_level=body.access_level,
        )
        return ds
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Slug already exists or invalid data")

@router.put("/{dataset_id}", response_model=DatasetResponse, summary="Update dataset")
async def update_dataset(
    dataset_id: int,
    body: DatasetUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    service = DatasetService(db)
    stmt = select(Dataset).where(Dataset.id == dataset_id)
    res = await db.execute(stmt)
    ds = res.scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    try:
        ds = await service.update(
            current_user,
            ds,
            title=body.title,
            description=body.description,
            category=body.category,
            tags=body.tags,
            source_url=body.source_url,
            license=body.license,
            access_level=body.access_level,
        )
        return ds
    except PermissionError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owner may update")

@router.delete("/{dataset_id}", response_model=dict, summary="Delete dataset")
async def delete_dataset(
    dataset_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    service = DatasetService(db)
    stmt = select(Dataset).where(Dataset.id == dataset_id)
    res = await db.execute(stmt)
    ds = res.scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    try:
        await service.delete(current_user, ds)
        return {"deleted": True}
    except PermissionError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owner may delete")

@router.post("/{dataset_id}/upload", response_model=DatasetResponse, summary="Upload dataset file")
async def upload_dataset_file(
    dataset_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    service = DatasetService(db)
    stmt = select(Dataset).where(Dataset.id == dataset_id)
    res = await db.execute(stmt)
    ds = res.scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    try:
        ds = await service.upload_file(current_user, ds, filename=file.filename, file_stream=file)
        return ds
    except PermissionError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owner may upload")
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

@router.post("/{dataset_id}/access", response_model=DatasetAccessResponse, summary="Grant dataset access")
async def grant_access(
    dataset_id: int,
    body: DatasetAccessGrantCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    service = DatasetService(db)
    stmt = select(Dataset).where(Dataset.id == dataset_id)
    res = await db.execute(stmt)
    ds = res.scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    try:
        grant = await service.grant_access(
            current_user, ds, user_id=body.user_id, access_type=body.access_type, expires_at=body.expires_at
        )
        return grant
    except PermissionError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owner may grant access")

@router.get("/{dataset_id}/access", response_model=list[DatasetAccessResponse], summary="List dataset access grants")
async def list_access(
    dataset_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    service = DatasetService(db)
    stmt = select(Dataset).where(Dataset.id == dataset_id)
    res = await db.execute(stmt)
    ds = res.scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    try:
        return await service.list_access(current_user, ds)
    except PermissionError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owner may list access")

@router.delete("/{dataset_id}/access/{grant_id}", response_model=dict, summary="Revoke dataset access")
async def revoke_access(
    dataset_id: int,
    grant_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    service = DatasetService(db)
    stmt = select(Dataset).where(Dataset.id == dataset_id)
    res = await db.execute(stmt)
    ds = res.scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    try:
        ok = await service.revoke_access(current_user, ds, grant_id)
        if not ok:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grant not found")
        return {"revoked": True}
    except PermissionError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owner may revoke access")

@router.post("/upload", response_model=DatasetResponse, summary="Create and upload dataset (single-step)")
async def upload_new_dataset(
    file: UploadFile = File(...),
    title: str = Form(...),
    category: str = Form(...),
    description: str | None = Form(None),
    tags: str | None = Form(None),
    is_public: bool = Form(True),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_any_roles([UserRole.RESEARCHER, UserRole.ANALYST, UserRole.DEVELOPER, UserRole.ADMIN])),
):
    service = DatasetService(db)
    # Parse tags from JSON or comma-separated string
    parsed_tags: list[str] = []
    if tags:
        try:
            maybe_json = json.loads(tags)
            if isinstance(maybe_json, list):
                parsed_tags = [str(t).strip() for t in maybe_json if str(t).strip()]
            else:
                parsed_tags = [s.strip() for s in str(tags).split(",") if s.strip()]
        except json.JSONDecodeError:
            parsed_tags = [s.strip() for s in str(tags).split(",") if s.strip()]

    access_level = AccessLevel.PUBLIC if is_public else AccessLevel.PRIVATE

    try:
        ds = await service.create(
            current_user,
            title=title,
            slug=None,  # auto-generate from title
            description=description,
            category=category,
            tags=parsed_tags,
            source_url=None,
            license=None,
            access_level=access_level,
        )
        # Use versioning for the initial upload (v1)
        ver, dedup = await service.create_version(current_user, ds, filename=file.filename, file_stream=file, notes=None)
        # Return dataset (current version already points to v1)
        return ds
    except HTTPException:
        raise
    except Exception as e:
        # Common case: slug uniqueness or invalid data
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

@router.get("/{dataset_id}/preview", summary="Stream a 25% CSV preview of the current dataset")
async def preview_dataset(
    dataset_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user_optional),
):
    service = DatasetService(db)
    ds = await service.get_access_checked(dataset_id, current_user)
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found or not accessible")
    if not ds.file_path or not os.path.exists(ds.file_path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not available")

    ext = (ds.file_format or Path(ds.file_path).suffix.lstrip(".")).lower()
    if ext != "csv":
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Preview supported only for CSV")

    gen = service.stream_csv_preview_generator(ds.file_path, percent=25)
    filename = f"{ds.slug}.preview.csv" if ds.slug else "preview.csv"
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
    return StreamingResponse(gen, media_type="text/csv", headers=headers)

@router.get("/{dataset_id}/download", summary="Download dataset file and increment counter")
async def download_dataset(
    dataset_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user_optional),
    request: Request = None,
):
    service = DatasetService(db)
    ds = await service.get_access_checked(dataset_id, current_user)
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found or not accessible")
    if not ds.file_path or not os.path.exists(ds.file_path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not available")

    # Gate full download by plan/grants; fallback to preview
    can_full = await service.can_download_full(current_user, ds)
    ext = (ds.file_format or Path(ds.file_path).suffix.lstrip(".")).lower()
    media_map = {
        "csv": "text/csv",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "xls": "application/vnd.ms-excel",
        "json": "application/json",
    }

    if can_full:
        await service.increment_download_count(ds)
        try:
            inc_dataset_download(dataset_id)
        except Exception:
            pass
        # Record download MB usage (if user present)
        if current_user:
            try:
                mb = float((ds.file_size or 0) / (1024 * 1024))
                usage = UsageService(db)
                await usage.record(current_user, dataset_id=ds.id, api_key_id=None, endpoint=request.url.path if request else f"/api/v1/datasets/{dataset_id}/download", units=mb, unit_type="download_mb")
            except Exception:
                pass
        media_type = media_map.get(ext, "application/octet-stream")
        filename = f"{ds.slug}.{ext}" if ext else Path(ds.file_path).name
        return FileResponse(ds.file_path, media_type=media_type, filename=filename)

    # Not entitled: serve preview (CSV only) or instruct client to use preview endpoint
    if ext == "csv":
        gen = service.stream_csv_preview_generator(ds.file_path, percent=25)
        filename = f"{ds.slug}.preview.csv" if ds.slug else "preview.csv"
        headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
        return StreamingResponse(gen, media_type="text/csv", headers=headers)
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not entitled for full download; use preview")

@router.post("/{dataset_id}/publish", response_model=DatasetResponse, summary="Publish dataset (owner only)")
async def publish_dataset(
    dataset_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    service = DatasetService(db)
    stmt = select(Dataset).where(Dataset.id == dataset_id)
    res = await db.execute(stmt)
    ds = res.scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    try:
        ds = await service.publish(current_user, ds)
        return ds
    except PermissionError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owner may publish")

# New: Version endpoints

@router.post("/{dataset_id}/versions", response_model=DatasetVersionResponse, summary="Upload a new dataset version")
async def upload_dataset_version(
    dataset_id: int,
    file: UploadFile = File(...),
    notes: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    service = DatasetService(db)
    stmt = select(Dataset).where(Dataset.id == dataset_id)
    res = await db.execute(stmt)
    ds = res.scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    if ds.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owner may upload versions")
    try:
        ver, dedup = await service.create_version(current_user, ds, filename=file.filename, file_stream=file, notes=notes)
        return ver
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

@router.get("/{dataset_id}/versions", response_model=list[DatasetVersionResponse], summary="List dataset versions")
async def list_dataset_versions(
    dataset_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user_optional),
):
    service = DatasetService(db)
    ds = await service.get_access_checked(dataset_id, current_user)
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found or not accessible")
    versions = await service.list_versions(ds)
    return versions

@router.get("/{dataset_id}/versions/{version_number}", summary="Download a specific dataset version")
async def download_dataset_version(
    dataset_id: int,
    version_number: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user_optional),
    request: Request = None,
):
    service = DatasetService(db)
    ds = await service.get_access_checked(dataset_id, current_user)
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found or not accessible")
    ver = await service.get_version(ds, version_number)
    if not ver:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version not found")
    if not os.path.exists(ver.file_path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not available")

    # Gate full version download by plan/grants; fallback to preview
    can_full = await service.can_download_full(current_user, ds)
    ext = (ver.file_format or Path(ver.file_path).suffix.lstrip(".")).lower()
    media_map = {
        "csv": "text/csv",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "xls": "application/vnd.ms-excel",
        "json": "application/json",
    }

    if can_full:
        await service.increment_download_count(ds)
        try:
            inc_dataset_download(dataset_id)
        except Exception:
            pass
        # Record download MB usage (if user present)
        if current_user:
            try:
                mb = float((ver.file_size or 0) / (1024 * 1024))
                usage = UsageService(db)
                await usage.record(current_user, dataset_id=ds.id, api_key_id=None, endpoint=request.url.path if request else f"/api/v1/datasets/{dataset_id}/versions/{version_number}", units=mb, unit_type="download_mb")
            except Exception:
                pass
        media_type = media_map.get(ext, "application/octet-stream")
        filename = f"{ds.slug}.v{ver.version_number}.{ext}" if ext else Path(ver.file_path).name
        return FileResponse(ver.file_path, media_type=media_type, filename=filename)

    if ext == "csv":
        gen = service.stream_csv_preview_generator(ver.file_path, percent=25)
        filename = f"{ds.slug}.v{ver.version_number}.preview.csv" if ds.slug else "preview.csv"
        headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
        return StreamingResponse(gen, media_type="text/csv", headers=headers)
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not entitled for full version; use preview")

@router.get("/{dataset_id}/versions/{version_number}/preview", summary="Stream a 25% CSV preview of a specific dataset version")
async def preview_dataset_version(
    dataset_id: int,
    version_number: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user_optional),
):
    service = DatasetService(db)
    ds = await service.get_access_checked(dataset_id, current_user)
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found or not accessible")
    ver = await service.get_version(ds, version_number)
    if not ver:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version not found")
    if not os.path.exists(ver.file_path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not available")

    ext = (ver.file_format or Path(ver.file_path).suffix.lstrip(".")).lower()
    if ext != "csv":
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Preview supported only for CSV")

    gen = service.stream_csv_preview_generator(ver.file_path, percent=25)
    filename = f"{ds.slug}.v{ver.version_number}.preview.csv" if ds.slug else "preview.csv"
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
    return StreamingResponse(gen, media_type="text/csv", headers=headers)