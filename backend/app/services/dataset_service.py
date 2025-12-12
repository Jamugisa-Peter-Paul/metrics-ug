from typing import Optional, List, Tuple
from pathlib import Path
import os
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, and_, func
from sqlalchemy.exc import IntegrityError
from app.core.config import settings
from app.models.dataset import Dataset, DatasetAccess, AccessLevel
from app.models.user import User
import aiofiles
import re
from datetime import datetime, timezone
from app.models.dataset import DatasetStatus
# New: bring in DatasetVersion and hashlib for checksums
from app.models.dataset import DatasetVersion
import hashlib
from app.models.user import UserPlan

class DatasetService:
    def __init__(self, db: AsyncSession):
        self.db = db
        base = Path(__file__).resolve().parent.parent.parent  # backend/
        self.upload_dir = base / settings.UPLOAD_DIR
        self.upload_dir.mkdir(parents=True, exist_ok=True)

    async def list_accessible(self, current_user: Optional[User], page: int = 1, page_size: int = 20, q: Optional[str] = None) -> List[Dataset]:
        stmt = select(Dataset)
        # Public datasets
        public_clause = Dataset.access_level == AccessLevel.PUBLIC
        if current_user:
            # Owner or explicitly granted
            owner_clause = Dataset.owner_id == current_user.id
            access_join = select(DatasetAccess.dataset_id).where(DatasetAccess.user_id == current_user.id).subquery()
            grant_clause = Dataset.id.in_(select(access_join.c.dataset_id))
            stmt = stmt.where(or_(public_clause, owner_clause, grant_clause))
        else:
            stmt = stmt.where(public_clause)
        if q:
            stmt = stmt.where(func.lower(Dataset.title).like(f"%{q.lower()}%"))
        stmt = stmt.order_by(Dataset.created_at.desc())
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def get_access_checked(self, dataset_id: int, current_user: Optional[User]) -> Optional[Dataset]:
        stmt = select(Dataset).where(Dataset.id == dataset_id)
        res = await self.db.execute(stmt)
        ds = res.scalar_one_or_none()
        if not ds:
            return None
        if ds.access_level == AccessLevel.PUBLIC:
            return ds
        if current_user and (ds.owner_id == current_user.id):
            return ds
        if current_user:
            grant_stmt = select(DatasetAccess).where(and_(DatasetAccess.dataset_id == ds.id, DatasetAccess.user_id == current_user.id))
            grant_res = await self.db.execute(grant_stmt)
            if grant_res.scalar_one_or_none():
                return ds
        return None

    async def create(
        self,
        current_user: User,
        *,
        title: str,
        slug: Optional[str],
        description: Optional[str],
        category: str,
        tags: Optional[List[str]],
        source_url: Optional[str],
        license: Optional[str],
        access_level: AccessLevel,
    ) -> Dataset:
        ds = Dataset(
            title=title,
            slug=slug or self.slugify(title),
            description=description or "",
            category=category,
            tags=tags or [],
            source_url=source_url,
            license=license or "CC-BY-4.0",
            access_level=access_level,
            owner_id=current_user.id,
        )
        self.db.add(ds)
        try:
            await self.db.flush()
            await self.db.commit()
            await self.db.refresh(ds)
            return ds
        except IntegrityError:
            await self.db.rollback()
            raise

    async def update(self, current_user: User, ds: Dataset, *, title: Optional[str], description: Optional[str], category: Optional[str], tags: Optional[List[str]], source_url: Optional[str], license: Optional[str], access_level: Optional[AccessLevel]) -> Dataset:
        if ds.owner_id != current_user.id:
            raise PermissionError("Not owner")
        if title is not None:
            ds.title = title
        if description is not None:
            ds.description = description
        if category is not None:
            ds.category = category
        if tags is not None:
            ds.tags = tags
        if source_url is not None:
            ds.source_url = source_url
        if license is not None:
            ds.license = license
        if access_level is not None:
            ds.access_level = access_level
        await self.db.flush()
        await self.db.commit()
        await self.db.refresh(ds)
        return ds

    async def delete(self, current_user: User, ds: Dataset) -> bool:
        if ds.owner_id != current_user.id:
            raise PermissionError("Not owner")
        await self.db.delete(ds)
        await self.db.commit()
        # Optionally remove file from disk
        if ds.file_path and os.path.exists(ds.file_path):
            try:
                os.remove(ds.file_path)
            except Exception:
                pass
        return True

    async def upload_file(self, current_user: User, ds: Dataset, *, filename: str, file_stream) -> Dataset:
        if ds.owner_id != current_user.id:
            raise PermissionError("Not owner")
        # ensure size limit while streaming
        target = self.upload_dir / f"dataset_{ds.id}_{Path(filename).name}"
        total = 0
        async with aiofiles.open(target, "wb") as out:
            while True:
                chunk = await file_stream.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > settings.MAX_FILE_SIZE:
                    raise ValueError("File too large")
                await out.write(chunk)
        ext = Path(filename).suffix.lstrip(".").lower()
        ds.file_path = str(target)
        ds.file_size = total
        ds.file_format = ext
        await self.db.flush()
        await self.db.commit()
        await self.db.refresh(ds)
        return ds

    async def slugify(self, s: str) -> str:
        s = s.strip().lower()
        s = re.sub(r"[\s_]+", "-", s)
        s = re.sub(r"[^a-z0-9\-]+", "", s)
        return s or "dataset"

    async def grant_access(self, current_user: User, ds: Dataset, *, user_id: int, access_type: str, expires_at: Optional[str]) -> DatasetAccess:
        if ds.owner_id != current_user.id:
            raise PermissionError("Not owner")
        grant = DatasetAccess(
            dataset_id=ds.id,
            user_id=user_id,
            access_type=access_type,
            granted_by=current_user.id,
            expires_at=expires_at,
        )
        self.db.add(grant)
        await self.db.flush()
        await self.db.commit()
        await self.db.refresh(grant)
        return grant

    async def list_access(self, current_user: User, ds: Dataset) -> List[DatasetAccess]:
        if ds.owner_id != current_user.id:
            raise PermissionError("Not owner")
        stmt = select(DatasetAccess).where(DatasetAccess.dataset_id == ds.id)
        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def revoke_access(self, current_user: User, ds: Dataset, grant_id: int) -> bool:
        if ds.owner_id != current_user.id:
            raise PermissionError("Not owner")
        stmt = select(DatasetAccess).where(DatasetAccess.id == grant_id, DatasetAccess.dataset_id == ds.id)
        res = await self.db.execute(stmt)
        grant = res.scalar_one_or_none()
        if not grant:
            return False
        await self.db.delete(grant)
        await self.db.commit()
        return True

    async def increment_download_count(self, ds: Dataset) -> None:
        ds.download_count = (ds.download_count or 0) + 1
        await self.db.flush()
        await self.db.commit()

    async def publish(self, current_user: User, ds: Dataset) -> Dataset:
        if ds.owner_id != current_user.id:
            raise PermissionError("Not owner")
        ds.status = DatasetStatus.PUBLISHED
        ds.published_at = datetime.now(timezone.utc)
        await self.db.flush()
        await self.db.commit()
        await self.db.refresh(ds)
        return ds

    # New: dataset versioning helpers
    async def _latest_version(self, ds: Dataset) -> Optional[DatasetVersion]:
        stmt = select(DatasetVersion).where(DatasetVersion.dataset_id == ds.id).order_by(DatasetVersion.version_number.desc())
        res = await self.db.execute(stmt)
        return res.scalars().first()

    async def list_versions(self, ds: Dataset) -> List[DatasetVersion]:
        stmt = select(DatasetVersion).where(DatasetVersion.dataset_id == ds.id).order_by(DatasetVersion.version_number.asc())
        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def get_version(self, ds: Dataset, version_number: int) -> Optional[DatasetVersion]:
        stmt = select(DatasetVersion).where(
            DatasetVersion.dataset_id == ds.id, DatasetVersion.version_number == version_number
        )
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    async def create_version(self, current_user: User, ds: Dataset, *, filename: str, file_stream, notes: Optional[str]) -> Tuple[DatasetVersion, bool]:
        if ds.owner_id != current_user.id:
            raise PermissionError("Not owner")
        # stream to a temporary path while computing checksum
        subdir = self.upload_dir / f"dataset_{ds.id}"
        subdir.mkdir(parents=True, exist_ok=True)
        temp_target = subdir / f"tmp_{Path(filename).name}"

        total = 0
        sha256 = hashlib.sha256()
        async with aiofiles.open(temp_target, "wb") as out:
            while True:
                chunk = await file_stream.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > settings.MAX_FILE_SIZE:
                    await out.close()
                    try:
                        os.remove(temp_target)
                    except Exception:
                        pass
                    raise ValueError("File too large")
                sha256.update(chunk)
                await out.write(chunk)
        checksum = sha256.hexdigest()
        ext = Path(filename).suffix.lstrip(".").lower()

        # Check latest version for deduplication
        latest = await self._latest_version(ds)
        if latest and latest.checksum == checksum:
            # Deduplicated: remove temp file and return latest
            try:
                os.remove(temp_target)
            except Exception:
                pass
            return latest, True

        # Determine next version number
        next_version = (latest.version_number + 1) if latest else 1
        final_target = subdir / f"v{next_version}_{Path(filename).name}"
        try:
            os.replace(temp_target, final_target)
        except Exception:
            # fallback to rename
            os.rename(temp_target, final_target)

        ver = DatasetVersion(
            dataset_id=ds.id,
            version_number=next_version,
            file_path=str(final_target),
            file_size=total,
            file_format=ext,
            checksum=checksum,
            notes=notes,
            created_by=current_user.id,
        )
        self.db.add(ver)
        await self.db.flush()

        # Update dataset's current version and file pointers
        ds.current_version = next_version
        ds.file_path = str(final_target)
        ds.file_size = total
        ds.file_format = ext

        await self.db.commit()
        await self.db.refresh(ver)
        await self.db.refresh(ds)
        return ver, False

    async def promote_version(self, current_user: User, ds: Dataset, version_number: int) -> Dataset:
        if ds.owner_id != current_user.id:
            raise PermissionError("Not owner")
        ver = await self.get_version(ds, version_number)
        if not ver:
            raise ValueError("Version not found")
        ds.current_version = ver.version_number
        ds.file_path = ver.file_path
        ds.file_size = ver.file_size
        ds.file_format = ver.file_format
        await self.db.flush()
        await self.db.commit()
        await self.db.refresh(ds)
        return ds

    async def _user_has_grant(self, user: User, ds: Dataset) -> bool:
        stmt = select(DatasetAccess).where(and_(DatasetAccess.dataset_id == ds.id, DatasetAccess.user_id == user.id))
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none() is not None

    async def can_download_full(self, user: Optional[User], ds: Dataset) -> bool:
        if user and user.id == ds.owner_id:
            return True
        # Explicit grants always unlock full
        if user and await self._user_has_grant(user, ds):
            return True
        # Premium requires plan
        if ds.access_level == AccessLevel.PREMIUM:
            if user and (user.plan in (UserPlan.PREMIUM, UserPlan.ENTERPRISE)):
                return True
            return False
        # Public: full only for owner or explicit grant; everyone else gets preview
        if ds.access_level == AccessLevel.PUBLIC:
            return False
        # Restricted/private: require owner/grant (covered above)
        return False

    def stream_csv_preview_generator(self, file_path: str, percent: int = 25):
        """
        Yields header + first N rows where N = floor(data_rows * percent/100).
        Assumes UTF-8 CSV. For large files this does two passes (count then yield).
        """
        def _count_rows(path: str) -> tuple[int, bytes]:
            header = b""
            data_rows = 0
            with open(path, "rb") as f:
                header = f.readline() or b""
                for _ in f:
                    data_rows += 1
            return data_rows, header

        def _generator():
            total_rows, header = _count_rows(file_path)
            limit = max(1, int((total_rows * percent) / 100))
            yielded = 0
            # Start streaming
            yield header
            with open(file_path, "rb") as f:
                _ = f.readline()  # skip header already yielded
                for line in f:
                    if yielded >= limit:
                        break
                    yielded += 1
                    yield line

        return _generator()