from typing import List, Optional, Dict, Any
from pydantic import BaseModel


class ProfileRequest(BaseModel):
    dataset_id: Optional[int] = None
    sample_rows: Optional[int] = 5000


class ColumnType(BaseModel):
    name: str
    dtype: str  # "numeric" | "categorical" | "boolean" | "datetime" | "text"


class NumericStats(BaseModel):
    mean: float
    median: float
    std: float
    min: float
    max: float
    q1: float
    q3: float


class CategoricalStats(BaseModel):
    unique: int
    top_values: List[Dict[str, Any]]  # { value, count }


class ProfileResponse(BaseModel):
    schema: List[ColumnType]
    missing_percents: Dict[str, float]
    numeric_stats: Dict[str, NumericStats]
    categorical_stats: Dict[str, CategoricalStats]
    correlations: List[Dict[str, float]]  # { a, b, r }


class TrainRequest(BaseModel):
    dataset_id: Optional[int] = None
    target: str
    test_size: float = 0.2
    random_state: Optional[int] = 42
    task: Optional[str] = None  # "regression" | "classification"


class ModelRanking(BaseModel):
    name: str
    params: Dict[str, Any]
    metrics: Dict[str, float]


class FeatureImportance(BaseModel):
    feature: str
    importance: float


class TrainResponse(BaseModel):
    task: str
    target: str
    best_model: ModelRanking
    rankings: List[ModelRanking]
    feature_importances: List[FeatureImportance]
    artifact_id: str
    artifact_url: str