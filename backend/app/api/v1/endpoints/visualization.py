from fastapi import APIRouter, Depends, HTTPException, status, Form
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.api.deps import get_current_user_optional
from app.services.visualization_service import VisualizationService
from typing import Optional, List

router = APIRouter()


@router.post("/distributions/{dataset_id}", summary="Generate distribution plots")
async def generate_distributions(
    dataset_id: int,
    sample_size: int = Form(10000),
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user_optional),
):
    """
    Generate histogram/distribution plots for all numeric columns.
    Returns base64-encoded PNG images.
    """
    svc = VisualizationService(db)
    try:
        result = await svc.generate_distribution_plots(
            dataset_id=dataset_id,
            sample_size=sample_size,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/correlation/{dataset_id}", summary="Generate correlation heatmap")
async def generate_correlation(
    dataset_id: int,
    sample_size: int = Form(10000),
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user_optional),
):
    """
    Generate correlation matrix heatmap for numeric features.
    Helps identify feature relationships and multicollinearity.
    """
    svc = VisualizationService(db)
    try:
        result = await svc.generate_correlation_heatmap(
            dataset_id=dataset_id,
            sample_size=sample_size,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/boxplots/{dataset_id}", summary="Generate boxplots for outlier detection")
async def generate_boxplots(
    dataset_id: int,
    sample_size: int = Form(10000),
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user_optional),
):
    """
    Generate boxplots for all numeric columns.
    Visualizes outliers using IQR method.
    """
    svc = VisualizationService(db)
    try:
        result = await svc.generate_boxplots(
            dataset_id=dataset_id,
            sample_size=sample_size,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/scatter-matrix/{dataset_id}", summary="Generate scatter plot matrix")
async def generate_scatter_matrix(
    dataset_id: int,
    columns: Optional[str] = Form(None),  # Comma-separated column names
    sample_size: int = Form(5000),
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user_optional),
):
    """
    Generate pairplot/scatter matrix for selected columns.
    Shows relationships between multiple features.
    """
    svc = VisualizationService(db)
    try:
        cols = columns.split(",") if columns else None
        result = await svc.generate_scatter_matrix(
            dataset_id=dataset_id,
            columns=cols,
            sample_size=sample_size,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
