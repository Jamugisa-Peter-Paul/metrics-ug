import sys
from pathlib import Path
import pytest
import pandas as pd
import numpy as np

THIS_DIR = Path(__file__).resolve().parent
BACKEND_DIR = THIS_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.services.deduplication_service import DeduplicationService
from app.services.geospatial_service import GeospatialService
from unittest.mock import AsyncMock, Mock, patch


@pytest.mark.asyncio
async def test_exact_duplicate_detection():
    """Test exact duplicate detection"""
    mock_db = AsyncMock()
    
    # Create dataset with exact duplicates
    df = pd.DataFrame({
        'col1': [1, 2, 3, 1, 2, 4],
        'col2': ['A', 'B', 'C', 'A', 'B', 'D'],
    })
    
    test_file = BACKEND_DIR / 'uploads' / 'test_duplicates.csv'
    test_file.parent.mkdir(exist_ok=True)
    df.to_csv(test_file, index=False)
    
    svc = DeduplicationService(mock_db)
    
    mock_dataset = Mock()
    mock_version = Mock()
    mock_version.file_path = str(test_file)
    
    with patch.object(svc.dataset_service, 'get_access_checked', return_value=mock_dataset):
        with patch.object(svc.dataset_service, '_latest_version', return_value=mock_version):
            result = await svc.analyze_duplicates(dataset_id=1, method='exact')
    
    # Assertions
    assert result['method'] == 'exact'
    assert result['total_rows'] == 6
    assert result['duplicate_rows'] == 4 # Rows 0,1,3,4 are duplicates (2 pairs)
    assert result['duplicate_percentage'] > 0
    
    # Cleanup
    test_file.unlink()


@pytest.mark.asyncio
async def test_remove_duplicates():
    """Test duplicate removal"""
    mock_db = AsyncMock()
    
    # Create dataset with duplicates    
    df = pd.DataFrame({
        'id': [1, 2, 3, 1, 2, 5],
        'value': ['A', 'B', 'C', 'A', 'B', 'E'],
    })
    
    test_file = BACKEND_DIR / 'uploads' / 'test_remove_dups.csv'
    test_file.parent.mkdir(exist_ok=True)
    df.to_csv(test_file,index=False)
    
    svc = DeduplicationService(mock_db)
    
    mock_dataset = Mock()
    mock_version = Mock()
    mock_version.file_path = str(test_file)
    
    with patch.object(svc.dataset_service, 'get_access_checked', return_value=mock_dataset):
        with patch.object(svc.dataset_service, '_latest_version', return_value=mock_version):
            result = await svc.remove_duplicates(
                dataset_id=1,
                keep='first',
                create_new_version=True,
            )
    
    # Assertions
    assert result['status'] == 'success'
    assert result['original_rows'] == 6
    assert result['removed_rows'] == 2  # Two duplicates removed
    assert result['cleaned_rows'] == 4
    
    # Cleanup
    test_file.unlink()
    if 'new_file' in result:
        Path(result['new_file']).unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_geospatial_radius_query():
    """Test radius-based geospatial query"""
    mock_db = AsyncMock()
    
    # Create geospatial dataset (coordinates around Kampala, Uganda)
    df = pd.DataFrame({
        'name': ['Point A', 'Point B', 'Point C', 'Point D'],
        'lat': [0.3476, 0.3163, 0.5000, 1.0000],  # Kampala area
        'lon': [32.5825, 32.5822, 32.6000, 33.0000],
    })
    
    test_file = BACKEND_DIR / 'uploads' / 'test_geospatial.csv'
    test_file.parent.mkdir(exist_ok=True)
    df.to_csv(test_file, index=False)
    
    try:
        svc = GeospatialService(mock_db)
        
        mock_dataset = Mock()
        mock_version = Mock()
        mock_version.file_path = str(test_file)
        
        with patch.object(svc.dataset_service, 'get_access_checked', return_value=mock_dataset):
            with patch.object(svc.dataset_service, '_latest_version', return_value=mock_version):
                result = await svc.query_radius(
                    dataset_id=1,
                    center_lat=0.3476,
                    center_lon=32.5825,
                    radius_km=10.0,
                )
        
        # Assertions
        assert 'points_within_radius' in result
        assert result['radius_km'] == 10.0
        assert result['total_points_searched'] == 4
        # At least 1 point should be within 10km of itself
        assert result['points_within_radius'] >= 1
        
    except ValueError as e:
        if "Geospatial libraries not available" in str(e):
            pytest.skip("Geospatial libraries not installed")
        raise
    finally:
        # Cleanup
        test_file.unlink()


@pytest.mark.asyncio
async def test_geospatial_validation():
    """Test coordinate validation"""
    mock_db = AsyncMock()
    
    # Dataset with some invalid coordinates
    df = pd.DataFrame({
        'latitude': [0.0, 45.0, 100.0, np.nan],  # One invalid (100), one missing
        'longitude': [0.0, 90.0, 180.0, 200.0],  # One invalid (200)
    })
    
    test_file = BACKEND_DIR / 'uploads' / 'test_validation.csv'
    test_file.parent.mkdir(exist_ok=True)
    df.to_csv(test_file, index=False)
    
    try:
        svc = GeospatialService(mock_db)
        
        mock_dataset = Mock()
        mock_version = Mock()
        mock_version.file_path = str(test_file)
        
        with patch.object(svc.dataset_service, 'get_access_checked', return_value=mock_dataset):
            with patch.object(svc.dataset_service, '_latest_version', return_value=mock_version):
                result = await svc.validate_coordinates(dataset_id=1)
        
        # Assertions
        assert result['has_geospatial_data'] == True
        assert result['total_rows'] == 4
        assert result['valid_coordinates'] < 4  # Not all are valid
        assert result['invalid_coordinates'] > 0
        assert result['missing_lat'] > 0
        
    except ValueError as e:
        if "Geospatial libraries not available" in str(e):
            pytest.skip("Geospatial libraries not installed")
        raise
    finally:
        # Cleanup
        test_file.unlink()


@pytest.mark.asyncio
async def test_complex_dataset_large():
    """Test handling of a larger complex dataset"""
    mock_db = AsyncMock()
    
    # Create complex dataset with 10K rows
    np.random.seed(42)
    n_rows = 10000
    n_features = 50
    
    data = {}
    for i in range(n_features):
        if i % 3 == 0:
            # Numeric with some missing
            col = np.random.randn(n_rows)
            col[np.random.choice(n_rows, size=int(n_rows * 0.1), replace=False)] = np.nan
            data[f'num_{i}'] = col
        elif i % 3 == 1:
            # Categorical
            data[f'cat_{i}'] = np.random.choice(['A', 'B', 'C', 'D', 'E'], n_rows)
        else:
            # High cardinality (IDs)
            data[f'id_{i}'] = np.arange(n_rows)
    
    # Add target for regression
    data['target'] = np.random.randn(n_rows) * 100
    
    df = pd.DataFrame(data)
    
    test_file = BACKEND_DIR / 'uploads' / 'test_complex_large.csv'
    test_file.parent.mkdir(exist_ok=True)
    df.to_csv(test_file, index=False)
    
    from app.services.ml_service import MLService
    svc = MLService(mock_db)
    
    mock_dataset = Mock()
    mock_version = Mock()
    mock_version.file_path = str(test_file)
    
    with patch.object(svc.dataset_service, 'get_access_checked', return_value=mock_dataset):
        with patch.object(svc.dataset_service, '_latest_version', return_value=mock_version):
            # Test profiling (should handle large dataset)
            profile_result = await svc.profile(dataset_id=1, sample_rows=5000)
            
            # Test training with subset for speed
            train_result = await svc.train(
                dataset_id=1,
                target='target',
                test_size=0.2,
                random_state=42,
            )
    
    # Assertions
    assert profile_result is not None
    assert 'schema' in profile_result
    assert train_result is not None
    assert train_result['task'] == 'regression'
    
    # Cleanup
    test_file.unlink()
    artifact_file = BACKEND_DIR / 'uploads' / 'ml' / f"{train_result['artifact_id']}.pkl"
    if artifact_file.exists():
        artifact_file.unlink()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
