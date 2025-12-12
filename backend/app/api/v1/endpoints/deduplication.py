from fastapi import APIRouter, Depends, HTTPException, status, Form
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.api.deps import get_current_user_optional
from app.services.deduplication_service import DeduplicationService
from typing import Optional, List

router = APIRouter()


@router.post("/analyze", summary="Analyze dataset for duplicates")
async def analyze_duplicates(
    dataset_id: int = Form(...),
    columns: Optional[str] = Form(None),  # Comma-separated column names
    method: str = Form("exact"),  # "exact" or "fuzzy"
    threshold: int = Form(90),  # For fuzzy matching
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user_optional),
):
    """
    Analyze a dataset for duplicate records.
    
    - **method**: "exact" for exact matches, "fuzzy" for similarity-based matching
    - **threshold**: Similarity threshold for fuzzy matching (0-100)
    - **columns**: Comma-separated list of columns to check (empty = all columns)
    """
    svc = DeduplicationService(db)
    try:
        cols = columns.split(",") if columns else None
        result = await svc.analyze_duplicates(
            dataset_id=dataset_id,
            columns=cols,
            method=method,
            threshold=threshold,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/remove", summary="Remove duplicates from dataset")
async def remove_duplicates(
    dataset_id: int = Form(...),
    columns: Optional[str] = Form(None),
    keep: str = Form("first"),  # "first", "last", or "none"
    create_new_version: bool = Form(True),
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user_optional),
):
    """
    Remove duplicate records from a dataset.
    
    - **keep**: Which duplicate to keep - "first", "last", or "none" (removes all duplicates)
    - **create_new_version**: If true, creates a new cleaned dataset file
    - **columns**: Comma-separated columns to check (empty = all columns)
    """
    svc = DeduplicationService(db)
    try:
        cols = columns.split(",") if columns else None
        keep_val = keep if keep != "none" else False
        
        result = await svc.remove_duplicates(
            dataset_id=dataset_id,
            columns=cols,
            keep=keep_val,
            create_new_version=create_new_version,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/hash-stats/{dataset_id}", summary="Get hash-based duplicate statistics")
async def get_hash_stats(
    dataset_id: int,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user_optional),
):
    """
    Get hash-based statistics for exact duplicate detection.
    Useful for understanding data quality.
    """
    svc = DeduplicationService(db)
    try:
        result = await svc.get_duplicate_hash_stats(dataset_id=dataset_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
