from fastapi import APIRouter, Depends, HTTPException, status, Form
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.api.deps import get_current_user_optional
from app.services.geospatial_service import GeospatialService
from typing import Optional, List
from pydantic import BaseModel

router = APIRouter()


class PolygonQuery(BaseModel):
    dataset_id: int
    polygon_coords: List[List[float]]  # [[lon1, lat1], [lon2, lat2], ...]
    lat_col: Optional[str] = None
    lon_col: Optional[str] = None


@router.post("/radius", summary="Query points within radius")
async def query_radius(
    dataset_id: int = Form(...),
    center_lat: float = Form(...),
    center_lon: float = Form(...),
    radius_km: float = Form(...),
    lat_col: Optional[str] = Form(None),
    lon_col: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user_optional),
):
    """
    Find all points within a specified radius of a center point.
    
    - **center_lat**: Latitude of center point
    - **center_lon**: Longitude of center point
    - **radius_km**: Radius in kilometers
    - **lat_col**: Latitude column name (auto-detected if not provided)
    - **lon_col**: Longitude column name (auto-detected if not provided)
    """
    svc = GeospatialService(db)
    try:
        result = await svc.query_radius(
            dataset_id=dataset_id,
            center_lat=center_lat,
            center_lon=center_lon,
            radius_km=radius_km,
            lat_col=lat_col,
            lon_col=lon_col,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/polygon", summary="Query points within polygon")
async def query_polygon(
    body: PolygonQuery,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user_optional),
):
    """
    Find all points within a polygon defined by coordinates.
    
    Polygon coordinates should be in format: [[lon1, lat1], [lon2, lat2], ...]
    The polygon will be closed automatically.
    """
    svc = GeospatialService(db)
    try:
        result = await svc.query_polygon(
            dataset_id=body.dataset_id,
            polygon_coords=body.polygon_coords,
            lat_col=body.lat_col,
            lon_col=body.lon_col,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/nearest", summary="Find K nearest neighbors")
async def find_nearest(
    dataset_id: int = Form(...),
    target_lat: float = Form(...),
    target_lon: float = Form(...),
    k: int = Form(10),
    lat_col: Optional[str] = Form(None),
    lon_col: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user_optional),
):
    """
    Find the K nearest points to a target location.
    
    - **target_lat**: Target latitude
    - **target_lon**: Target longitude
    - **k**: Number of nearest neighbors to return
    """
    svc = GeospatialService(db)
    try:
        result = await svc.find_nearest(
            dataset_id=dataset_id,
            target_lat=target_lat,
            target_lon=target_lon,
            k=k,
            lat_col=lat_col,
            lon_col=lon_col,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/validate/{dataset_id}", summary="Validate geospatial data")
async def validate_coordinates(
    dataset_id: int,
    lat_col: Optional[str] = None,
    lon_col: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user_optional),
):
    """
    Validate geospatial coordinates in a dataset.
    
    Returns statistics about coordinate validity, missing values, and ranges.
    """
    svc = GeospatialService(db)
    try:
        result = await svc.validate_coordinates(
            dataset_id=dataset_id,
            lat_col=lat_col,
            lon_col=lon_col,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
