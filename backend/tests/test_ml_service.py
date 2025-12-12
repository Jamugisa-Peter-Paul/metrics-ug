import sys
from pathlib import Path
import pytest
import pandas as pd
import numpy as np
from io import StringIO

THIS_DIR = Path(__file__).resolve().parent
BACKEND_DIR = THIS_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.services.ml_service import MLService
from app.services.dataset_service import DatasetService
from unittest.mock import AsyncMock, Mock, patch
import asyncio


@pytest.mark.asyncio
async def test_ml_profile_service():
    """Test ML profiling with various data types"""
    # Create mock database session
    mock_db = AsyncMock()
    
    # Create test dataset
    df = pd.DataFrame({
        'numeric_col': [1, 2, 3, 4, 5, np.nan],
        'categorical_col': ['A', 'B', 'A', 'C', 'B', 'A'],
        'text_col': ['hello world', 'foo bar', 'test data', 'more text', 'sample', 'example'],
    })
    
    # Save test dataset
    test_file = BACKEND_DIR / 'uploads' / 'test_profile.csv'
    test_file.parent.mkdir(exist_ok=True)
    df.to_csv(test_file, index=False)
    
    # Mock service
    svc = MLService(mock_db)
    
    # Mock dataset access
    mock_dataset = Mock()
    mock_version = Mock()
    mock_version.file_path = str(test_file)
    
    with patch.object(svc.dataset_service, 'get_access_checked', return_value=mock_dataset):
        with patch.object(svc.dataset_service, '_latest_version', return_value=mock_version):
            result = await svc.profile(dataset_id=1, sample_rows=None)
    
    # Assertions
    assert 'schema' in result
    assert 'missing_percents' in result
    assert 'numeric_stats' in result
    assert 'categorical_stats' in result
    
    # Check numeric stats
    assert 'numeric_col' in result['numeric_stats']
    assert result['numeric_stats']['numeric_col']['mean'] == pytest.approx(3.0, rel=0.1)
    
    # Check categorical stats
    assert 'categorical_col' in result['categorical_stats']
    assert result['categorical_stats']['categorical_col']['unique'] == 3
    
    # Check missing percentages
    assert result['missing_percents']['numeric_col'] > 0
    
    # Cleanup
    test_file.unlink()


@pytest.mark.asyncio
async def test_automl_regression():
    """Test AutoML with regression task"""
    mock_db = AsyncMock()
    
    # Create regression dataset
    np.random.seed(42)
    df = pd.DataFrame({
        'feature1': np.random.randn(100),
        'feature2': np.random.randn(100),
        'feature3': np.random.choice(['A', 'B', 'C'], 100),
        'target': np.random.randn(100) * 10 + 50,
    })
    
    test_file = BACKEND_DIR / 'uploads' / 'test_automl_regression.csv'
    test_file.parent.mkdir(exist_ok=True)
    df.to_csv(test_file, index=False)
    
    svc = MLService(mock_db)
    
    mock_dataset = Mock()
    mock_version = Mock()
    mock_version.file_path = str(test_file)
    
    with patch.object(svc.dataset_service, 'get_access_checked', return_value=mock_dataset):
        with patch.object(svc.dataset_service, '_latest_version', return_value=mock_version):
            result = await svc.automl_train(
                dataset_id=1,
                target='target',
                test_size=0.2,
                random_state=42,
                task='regression',
                cv_folds=2,  # Small for speed
            )
    
    # Assertions
    assert result['task'] == 'regression'
    assert result['target'] == 'target'
    assert 'best_model' in result
    assert 'all_models' in result
    assert len(result['all_models']) >= 3  # Should have multiple models
    assert 'training_info' in result
    assert result['training_info']['n_models_trained'] >= 3
    
    # Check metrics
    assert 'rmse' in result['best_model']['metrics']
    assert 'r2' in result['best_model']['metrics']
    
    # Cleanup
    test_file.unlink()
    artifact_file = BACKEND_DIR / 'uploads' / 'ml' / f"{result['artifact_id']}.pkl"
    if artifact_file.exists():
        artifact_file.unlink()


@pytest.mark.asyncio
async def test_automl_classification():
    """Test AutoML with classification task"""
    mock_db = AsyncMock()
    
    # Create classification dataset
    np.random.seed(42)
    df = pd.DataFrame({
        'feature1': np.random.randn(100),
        'feature2': np.random.randn(100),
        'feature3': np.random.choice(['X', 'Y'], 100),
        'target': np.random.choice(['Class_A', 'Class_B', 'Class_C'], 100),
    })
    
    test_file = BACKEND_DIR / 'uploads' / 'test_automl_classification.csv'
    test_file.parent.mkdir(exist_ok=True)
    df.to_csv(test_file, index=False)
    
    svc = MLService(mock_db)
    
    mock_dataset = Mock()
    mock_version = Mock()
    mock_version.file_path = str(test_file)
    
    with patch.object(svc.dataset_service, 'get_access_checked', return_value=mock_dataset):
        with patch.object(svc.dataset_service, '_latest_version', return_value=mock_version):
            result = await svc.automl_train(
                dataset_id=1,
                target='target',
                test_size=0.2,
                random_state=42,
                cv_folds=2,
            )
    
    # Assertions
    assert result['task'] == 'classification'
    assert 'best_model' in result
    assert len(result['all_models']) >= 3
    assert 'accuracy' in result['best_model']['metrics']
    assert 'f1_macro' in result['best_model']['metrics']
    
    # Cleanup
    test_file.unlink()
    artifact_file = BACKEND_DIR / 'uploads' / 'ml' / f"{result['artifact_id']}.pkl"
    if artifact_file.exists():
        artifact_file.unlink()


@pytest.mark.asyncio
async def test_ml_with_missing_values():
    """Test ML training handles missing values correctly"""
    mock_db = AsyncMock()
    
    # Dataset with missing values
    df = pd.DataFrame({
        'feature1': [1, 2, np.nan, 4, 5, 6],
        'feature2': ['A', np.nan, 'B', 'A', 'B', 'A'],
        'target': [0, 1, 0, 1, 0, 1],
    })
    
    test_file = BACKEND_DIR / 'uploads' / 'test_missing_values.csv'
    test_file.parent.mkdir(exist_ok=True)
    df.to_csv(test_file, index=False)
    
    svc = MLService(mock_db)
    
    mock_dataset = Mock()
    mock_version = Mock()
    mock_version.file_path = str(test_file)
    
    with patch.object(svc.dataset_service, 'get_access_checked', return_value=mock_dataset):
        with patch.object(svc.dataset_service, '_latest_version', return_value=mock_version):
            result = await svc.automl_train(
                dataset_id=1,
                target='target',
                test_size=0.2,
                random_state=42,
                cv_folds=2,
            )
    
    # Should complete without errors
    assert result is not None
    assert result['task'] == 'classification'
    
    # Cleanup
    test_file.unlink()
    artifact_file = BACKEND_DIR / 'uploads' / 'ml' / f"{result['artifact_id']}.pkl"
    if artifact_file.exists():
        artifact_file.unlink()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
