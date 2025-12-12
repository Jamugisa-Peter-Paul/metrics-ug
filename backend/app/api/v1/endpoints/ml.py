from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.api.deps import get_current_user_optional
from app.services.ml_service import MLService
from app.services.dataset_service import DatasetService
from fastapi import UploadFile, File, Form
from fastapi.responses import FileResponse
import os
from app.core.config import settings

router = APIRouter()


@router.post("/profile", summary="Profile a dataset using pandas")
async def profile(
    dataset_id: int | None = Form(None),
    sample_rows: int | None = Form(5000),
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user_optional),
):
    if not dataset_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="dataset_id is required")
    svc = MLService(db)
    try:
        res = await svc.profile(dataset_id=dataset_id, sample_rows=sample_rows)
        return res
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/train", summary="Train multiple models and return the best with metrics and artifact")
async def train(
    dataset_id: int = Form(...),
    target: str = Form(...),
    test_size: float = Form(0.2),
    random_state: int = Form(42),
    task: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user_optional),
):
    svc = MLService(db)
    try:
        res = await svc.train(dataset_id=dataset_id, target=target, test_size=test_size, random_state=random_state, task=task)
        return res
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/automl", summary="AutoML: Train 10+ models with comprehensive hyperparameter tuning")
async def automl_train(
    dataset_id: int = Form(...),
    target: str = Form(...),
    test_size: float = Form(0.2),
    random_state: int = Form(42),
    task: str | None = Form(None),
    feature_engineering: bool = Form(True),
    cv_folds: int = Form(3),
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user_optional),
):
    """
    AutoML endpoint that trains multiple algorithms with hyperparameter optimization.
    
    Trains 10+ models including:
    - LinearRegression, Ridge, Lasso
    - DecisionTree, RandomForest, GradientBoosting
    - KNN, SVM, XGBoost (if available)
    
    Returns comprehensive comparison with metrics for all models.
    """
    svc = MLService(db)
    try:
        res = await svc.automl_train(
            dataset_id=dataset_id,
            target=target,
            test_size=test_size,
            random_state=random_state,
            task=task,
            feature_engineering=feature_engineering,
            cv_folds=cv_folds,
        )
        return res
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/artifacts/{artifact_id}", summary="Download a trained model artifact")
async def download_artifact(artifact_id: str):
    path = os.path.join(settings.UPLOAD_DIR, "ml", f"{artifact_id}.pkl")
    if not os.path.exists(path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artifact not found")
    return FileResponse(path, media_type="application/octet-stream", filename=f"model_{artifact_id}.pkl")