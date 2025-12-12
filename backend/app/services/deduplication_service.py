from typing import Optional, Dict, List, Any
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.dataset_service import DatasetService
from app.models.dataset import Dataset
import pandas as pd
import hashlib
import uuid
from fuzzywuzzy import fuzz
from pathlib import Path


class DeduplicationService:
    """
    Service for detecting and removing duplicate records in datasets.
    Supports exact matching and fuzzy matching with configurable thresholds.
    """

    def __init__(self, db: AsyncSession):
        self.db = db
        self.dataset_service = DatasetService(db)

    async def _read_dataset(self, dataset_id: int) -> tuple[pd.DataFrame, str]:
        """Read dataset and return DataFrame and file path"""
        ds = await self.dataset_service.get_access_checked(dataset_id, None)
        if not ds:
            raise ValueError("Dataset not found or not accessible")
        ver = await self.dataset_service._latest_version(ds)
        if not ver or not ver.file_path:
            raise ValueError("Dataset file not available")
        
        try:
            df = pd.read_csv(ver.file_path)
            return df, ver.file_path
        except Exception as e:
            raise ValueError(f"Failed to read CSV: {e}")

    def _compute_row_hash(self, row: pd.Series) -> str:
        """Compute hash for a row (exact duplicate detection)"""
        row_str = "|".join([str(v) for v in row.values])
        return hashlib.md5(row_str.encode()).hexdigest()

    async def analyze_duplicates(
        self,
        dataset_id: int,
        columns: Optional[List[str]] = None,
        method: str = "exact",
        threshold: int = 90,
    ) -> Dict[str, Any]:
        """
        Analyze dataset for duplicates.
        
        Args:
            dataset_id: Dataset to analyze
            columns: Specific columns to check (None = all columns)
            method: "exact" or "fuzzy"
            threshold: Similarity threshold for fuzzy matching (0-100)
        
        Returns:
            Analysis report with duplicate statistics
        """
        df, file_path = await self._read_dataset(dataset_id)
        
        original_count = len(df)
        
        # Select columns to check
        check_cols = columns if columns else list(df.columns)
        subset_df = df[check_cols].copy()
        
        if method == "exact":
            # Exact duplicate detection
            duplicates_mask = subset_df.duplicated(keep=False)
            duplicate_count = duplicates_mask.sum()
            unique_duplicate_groups = subset_df[duplicates_mask].duplicated(keep='first').sum()
            
            # Get sample duplicates
            if duplicate_count > 0:
                dup_df = df[duplicates_mask].head(100)
                sample_duplicates = dup_df.to_dict(orient="records")
            else:
                sample_duplicates = []
            
            return {
                "method": "exact",
                "total_rows": original_count,
                "duplicate_rows": int(duplicate_count),
                "unique_rows": original_count - int(unique_duplicate_groups),
                "duplicate_percentage": float(duplicate_count / max(original_count, 1) * 100),
                "columns_checked": check_cols,
                "sample_duplicates": sample_duplicates[:10],
            }
        
        elif method == "fuzzy":
            # Fuzzy matching (more expensive, sample-based)
            # For large datasets, we sample to avoid O(n²) complexity
            sample_size = min(1000, len(df))
            sampled_df = subset_df.sample(n=sample_size, random_state=42) if len(df) > sample_size else subset_df
            
            fuzzy_duplicates = []
            processed = set()
            
            for idx1, row1 in sampled_df.iterrows():
                if idx1 in processed:
                    continue
                    
                row1_str = " ".join([str(v) for v in row1.values])
                matches = []
                
                for idx2, row2 in sampled_df.iterrows():
                    if idx1 >= idx2 or idx2 in processed:
                        continue
                    
                    row2_str = " ".join([str(v) for v in row2.values])
                    similarity = fuzz.ratio(row1_str, row2_str)
                    
                    if similarity >= threshold:
                        matches.append({
                            "index": int(idx2),
                            "similarity": similarity,
                        })
                        processed.add(idx2)
                
                if matches:
                    fuzzy_duplicates.append({
                        "primary_index": int(idx1),
                        "matches": matches,
                    })
                    processed.add(idx1)
            
            return {
                "method": "fuzzy",
                "threshold": threshold,
                "total_rows": original_count,
                "sampled_rows": sample_size,
                "fuzzy_duplicate_groups": len(fuzzy_duplicates),
                "columns_checked": check_cols,
                "sample_groups": fuzzy_duplicates[:5],
                "note": "Fuzzy matching performed on sample for performance",
            }
        
        else:
            raise ValueError(f"Unknown method: {method}")

    async def remove_duplicates(
        self,
        dataset_id: int,
        columns: Optional[List[str]] = None,
        keep: str = "first",
        create_new_version: bool = True,
    ) -> Dict[str, Any]:
        """
        Remove duplicates from dataset.
        
        Args:
            dataset_id: Dataset to deduplicate
            columns: Columns to check for duplicates
            keep: Which duplicate to keep ('first', 'last', False=remove all)
            create_new_version: Create new dataset version with cleaned data
        
        Returns:
            Deduplication result
        """
        df, file_path = await self._read_dataset(dataset_id)
        
        original_count = len(df)
        
        # Remove duplicates
        check_cols = columns if columns else None
        df_dedup = df.drop_duplicates(subset=check_cols, keep=keep)
        
        removed_count = original_count - len(df_dedup)
        
        if create_new_version and removed_count > 0:
            # Save deduplicated data as new version
            output_filename = f"dedup_{uuid.uuid4().hex[:8]}.csv"
            output_path = Path(file_path).parent / output_filename
            df_dedup.to_csv(output_path, index=False)
            
            return {
                "status": "success",
                "original_rows": original_count,
                "cleaned_rows": len(df_dedup),
                "removed_rows": removed_count,
                "removal_percentage": float(removed_count / max(original_count, 1) * 100),
                "new_file": str(output_path),
                "columns_checked": check_cols if check_cols else "all",
                "keep_strategy": keep,
            }
        else:
            return {
                "status": "no_duplicates" if removed_count == 0 else "analyzed",
                "original_rows": original_count,
                "duplicate_rows": removed_count,
                "message": "No duplicates found" if removed_count == 0 else "Analysis only, no new version created",
            }

    async def get_duplicate_hash_stats(self, dataset_id: int) -> Dict[str, Any]:
        """Get statistics about row hashes for exact duplicate detection"""
        df, _ = await self._read_dataset(dataset_id)
        
        # Compute hash for each row
        df['_row_hash'] = df.apply(self._compute_row_hash, axis=1)
        
        hash_counts = df['_row_hash'].value_counts()
        duplicated_hashes = hash_counts[hash_counts > 1]
        
        return {
            "total_rows": len(df),
            "unique_hashes": len(hash_counts),
            "duplicate_hashes": len(duplicated_hashes),
            "most_common_duplicates": [
                {"hash": h, "count": int(c)}
                for h, c in duplicated_hashes.head(10).items()
            ],
        }
