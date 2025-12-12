from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.dataset_service import DatasetService
import pandas as pd
import numpy as np

try:
    from geopy.distance import geodesic
    from shapely.geometry import Point, Polygon
    from shapely import wkt
    HAS_GEO = True
except ImportError:
    HAS_GEO = False


class GeospatialService:
    """
    Service for geospatial operations on datasets.
    Supports radius queries, polygon containment, and proximity searches.
    """

    def __init__(self, db: AsyncSession):
        self.db = db
        self.dataset_service = DatasetService(db)

    async def _read_dataset(self, dataset_id: int) -> pd.DataFrame:
        """Read dataset and return DataFrame"""
        ds = await self.dataset_service.get_access_checked(dataset_id, None)
        if not ds:
            raise ValueError("Dataset not found or not accessible")
        ver = await self.dataset_service._latest_version(ds)
        if not ver or not ver.file_path:
            raise ValueError("Dataset file not available")
        
        try:
            return pd.read_csv(ver.file_path)
        except Exception as e:
            raise ValueError(f"Failed to read CSV: {e}")

    def _detect_latlon_columns(self, df: pd.DataFrame) -> Tuple[Optional[str], Optional[str]]:
        """Auto-detect latitude and longitude columns"""
        lat_candidates = ['lat', 'latitude', 'Latitude', 'LAT', 'y']
        lon_candidates = ['lon', 'long', 'longitude', 'Longitude', 'LON', 'lng', 'x']
        
        lat_col = None
        lon_col = None
        
        for col in df.columns:
            col_lower = col.lower()
            if any(c in col_lower for c in ['lat']):
                lat_col = col
            if any(c in col_lower for c in ['lon', 'lng', 'long']):
                lon_col = col
        
        return lat_col, lon_col

    async def query_radius(
        self,
        dataset_id: int,
        center_lat: float,
        center_lon: float,
        radius_km: float,
        lat_col: Optional[str] = None,
        lon_col: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Find all points within a radius of a center point.
        
        Args:
            dataset_id: Dataset to query
            center_lat: Center latitude
            center_lon: Center longitude
            radius_km: Radius in kilometers
            lat_col: Latitude column name (auto-detected if None)
            lon_col: Longitude column name (auto-detected if None)
        
        Returns:
            Results with matching records and statistics
        """
        if not HAS_GEO:
            raise ValueError("Geospatial libraries not available. Install geopy and shapely.")
        
        df = await self._read_dataset(dataset_id)
        
        # Auto-detect columns if not provided
        if not lat_col or not lon_col:
            detected_lat, detected_lon = self._detect_latlon_columns(df)
            lat_col = lat_col or detected_lat
            lon_col = lon_col or detected_lon
        
        if not lat_col or not lon_col:
            raise ValueError(f"Could not detect lat/lon columns. Available columns: {list(df.columns)}")
        
        if lat_col not in df.columns or lon_col not in df.columns:
            raise ValueError(f"Columns {lat_col} or {lon_col} not found in dataset")
        
        # Calculate distances
        center_point = (center_lat, center_lon)
        distances = []
        
        for idx, row in df.iterrows():
            try:
                lat = float(row[lat_col])
                lon = float(row[lon_col])
                point = (lat, lon)
                distance = geodesic(center_point, point).kilometers
                distances.append(distance)
            except (ValueError, TypeError):
                distances.append(np.nan)
        
        df['_distance_km'] = distances
        
        # Filter by radius
        results_df = df[df['_distance_km'] <= radius_km].copy()
        results_df = results_df.sort_values('_distance_km')
        
        return {
            "center": {"lat": center_lat, "lon": center_lon},
            "radius_km": radius_km,
            "total_points_searched": len(df),
            "points_within_radius": len(results_df),
            "lat_column": lat_col,
            "lon_column": lon_col,
            "results": results_df.head(1000).to_dict(orient="records"),  # Limit to 1000 results
            "statistics": {
                "min_distance": float(results_df['_distance_km'].min()) if len(results_df) > 0 else None,
                "max_distance": float(results_df['_distance_km'].max()) if len(results_df) > 0 else None,
                "avg_distance": float(results_df['_distance_km'].mean()) if len(results_df) > 0 else None,
            }
        }

    async def query_polygon(
        self,
        dataset_id: int,
        polygon_coords: List[List[float]],  # List of [lon, lat] pairs
        lat_col: Optional[str] = None,
        lon_col: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Find all points within a polygon.
        
        Args:
            dataset_id: Dataset to query
            polygon_coords: List of [longitude, latitude] coordinate pairs defining polygon
            lat_col: Latitude column name
            lon_col: Longitude column name
        
        Returns:
            Results with matching records
        """
        if not HAS_GEO:
            raise ValueError("Geospatial libraries not available.")
        
        df = await self._read_dataset(dataset_id)
        
        # Auto-detect columns
        if not lat_col or not lon_col:
            detected_lat, detected_lon = self._detect_latlon_columns(df)
            lat_col = lat_col or detected_lat
            lon_col = lon_col or detected_lon
        
        if not lat_col or not lon_col:
            raise ValueError("Could not detect lat/lon columns")
        
        # Create polygon
        try:
            # Polygon expects (lon, lat) order
            polygon = Polygon(polygon_coords)
        except Exception as e:
            raise ValueError(f"Invalid polygon coordinates: {e}")
        
        # Check containment
        contained = []
        for idx, row in df.iterrows():
            try:
                lat = float(row[lat_col])
                lon = float(row[lon_col])
                point = Point(lon, lat)  # Note: Point uses (lon, lat) order
                if polygon.contains(point):
                    contained.append(idx)
            except (ValueError, TypeError):
                continue
        
        results_df = df.loc[contained]
        
        return {
            "polygon_vertices": len(polygon_coords),
            "polygon_area_deg2": float(polygon.area),
            "total_points_searched": len(df),
            "points_within_polygon": len(results_df),
            "lat_column": lat_col,
            "lon_column": lon_col,
            "results": results_df.head(1000).to_dict(orient="records"),
        }

    async def find_nearest(
        self,
        dataset_id: int,
        target_lat: float,
        target_lon: float,
        k: int = 10,
        lat_col: Optional[str] = None,
        lon_col: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Find K nearest neighbors to a target point.
        
        Args:
            dataset_id: Dataset to search
            target_lat: Target latitude
            target_lon: Target longitude
            k: Number of nearest neighbors to return
            lat_col: Latitude column name
            lon_col: Longitude column name
        
        Returns:
            K nearest points with distances
        """
        if not HAS_GEO:
            raise ValueError("Geospatial libraries not available.")
        
        df = await self._read_dataset(dataset_id)
        
        # Auto-detect columns
        if not lat_col or not lon_col:
            detected_lat, detected_lon = self._detect_latlon_columns(df)
            lat_col = lat_col or detected_lat
            lon_col = lon_col or detected_lon
        
        if not lat_col or not lon_col:
            raise ValueError("Could not detect lat/lon columns")
        
        # Calculate all distances
        target_point = (target_lat, target_lon)
        distances = []
        
        for idx, row in df.iterrows():
            try:
                lat = float(row[lat_col])
                lon = float(row[lon_col])
                point = (lat, lon)
                distance = geodesic(target_point, point).kilometers
                distances.append(distance)
            except (ValueError, TypeError):
                distances.append(np.inf)
        
        df['_distance_km'] = distances
        
        # Get k nearest
        nearest_df = df.nsmallest(k, '_distance_km')
        
        return {
            "target": {"lat": target_lat, "lon": target_lon},
            "k": k,
            "total_points_searched": len(df),
            "lat_column": lat_col,
            "lon_column": lon_col,
            "nearest_neighbors": nearest_df.to_dict(orient="records"),
        }

    async def validate_coordinates(
        self,
        dataset_id: int,
        lat_col: Optional[str] = None,
        lon_col: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Validate geospatial data in dataset.
        
        Returns statistics about coordinate validity.
        """
        df = await self._read_dataset(dataset_id)
        
        # Auto-detect columns
        if not lat_col or not lon_col:
            detected_lat, detected_lon = self._detect_latlon_columns(df)
            lat_col = lat_col or detected_lat
            lon_col = lon_col or detected_lon
        
        if not lat_col or not lon_col:
            return {
                "has_geospatial_data": False,
                "message": "No lat/lon columns detected",
                "available_columns": list(df.columns),
            }
        
        # Validate ranges
        lat_valid = df[lat_col].between(-90, 90)
        lon_valid = df[lon_col].between(-180, 180)
        both_valid = lat_valid & lon_valid
        
        # Check for missing values
        lat_missing = df[lat_col].isna()
        lon_missing = df[lon_col].isna()
        
        return {
            "has_geospatial_data": True,
            "lat_column": lat_col,
            "lon_column": lon_col,
            "total_rows": len(df),
            "valid_coordinates": int(both_valid.sum()),
            "invalid_coordinates": int((~both_valid).sum()),
            "missing_lat": int(lat_missing.sum()),
            "missing_lon": int(lon_missing.sum()),
            "lat_range": [float(df[lat_col].min()), float(df[lat_col].max())],
            "lon_range": [float(df[lon_col].min()), float(df[lon_col].max())],
            "validity_percentage": float(both_valid.sum() / len(df) * 100) if len(df) > 0 else 0,
        }
