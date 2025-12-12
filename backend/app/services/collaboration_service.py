from typing import Optional, List, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from app.models.collaboration import Comment, Annotation, Share, Activity
from app.models.user import User
from app.models.dataset import Dataset
from datetime import datetime, timezone
import json


class CollaborationService:
    """Service for managing collaboration features"""

    def __init__(self, db: AsyncSession):
        self.db = db

    # Comment methods
    async def create_comment(
        self,
        dataset_id: int,
        user: User,
        content: str,
        parent_id: Optional[int] = None,
    ) -> Comment:
        """Create a new comment on a dataset"""
        comment = Comment(
            dataset_id=dataset_id,
            user_id=user.id,
            content=content,
            parent_id=parent_id,
        )
        self.db.add(comment)
        
        # Log activity
        activity = Activity(
            dataset_id=dataset_id,
            user_id=user.id,
            activity_type="comment",
            description=f"{user.username} commented on dataset",
            meta_data=json.dumps({"comment_id": comment.id}),
        )
        self.db.add(activity)
        
        await self.db.commit()
        await self.db.refresh(comment)
        return comment

    async def get_comments(
        self,
        dataset_id: int,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Comment]:
        """Get comments for a dataset"""
        result = await self.db.execute(
            select(Comment)
            .where(and_(Comment.dataset_id == dataset_id, Comment.is_deleted == False))
            .order_by(Comment.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def delete_comment(self, comment_id: int, user: User) -> bool:
        """Soft delete a comment (must be owner)"""
        result = await self.db.execute(
            select(Comment).where(Comment.id == comment_id)
        )
        comment = result.scalar_one_or_none()
        
        if not comment or comment.user_id != user.id:
            return False
        
        comment.is_deleted = True
        await self.db.commit()
        return True

    # Annotation methods
    async def create_annotation(
        self,
        dataset_id: int,
        user: User,
        annotation_type: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Annotation:
        """Create an annotation on a dataset"""
        annotation = Annotation(
            dataset_id=dataset_id,
            user_id=user.id,
            annotation_type=annotation_type,
            content=content,
            meta_data=json.dumps(metadata) if metadata else None,
        )
        self.db.add(annotation)
        
        # Log activity
        activity = Activity(
            dataset_id=dataset_id,
            user_id=user.id,
            activity_type="annotate",
            description=f"{user.username} added {annotation_type} annotation",
        )
        self.db.add(activity)
        
        await self.db.commit()
        await self.db.refresh( annotation)
        return annotation

    async def get_annotations(
        self,
        dataset_id: int,
        annotation_type: Optional[str] = None,
    ) -> List[Annotation]:
        """Get annotations for a dataset"""
        query = select(Annotation).where(Annotation.dataset_id == dataset_id)
        
        if annotation_type:
            query = query.where(Annotation.annotation_type == annotation_type)
        
        result = await self.db.execute(query.order_by(Annotation.created_at.desc()))
        return list(result.scalars().all())

    # Share methods
    async def share_dataset(
        self,
        dataset_id: int,
        user: User,
        shared_with_id: Optional[int],
        permission: str = "view",
        message: Optional[str] = None,
        expires_at: Optional[datetime] = None,
    ) -> Share:
        """Share a dataset with another user or publicly"""
        share = Share(
            dataset_id=dataset_id,
            shared_by=user.id,
            shared_with=shared_with_id,
            permission=permission,
            message=message,
            expires_at=expires_at,
        )
        self.db.add(share)
        
        # Log activity
        recipient_desc = "publicly" if not shared_with_id else f"with user {shared_with_id}"
        activity = Activity(
            dataset_id=dataset_id,
            user_id=user.id,
            activity_type="share",
            description=f"{user.username} shared dataset {recipient_desc}",
        )
        self.db.add(activity)
        
        await self.db.commit()
        await self.db.refresh(share)
        return share

    async def get_shares(
        self,
        dataset_id: Optional[int] = None,
        user_id: Optional[int] = None,
    ) -> List[Share]:
        """Get shares for a dataset or by/to a user"""
        query = select(Share).where(Share.is_active == True)
        
        if dataset_id:
            query = query.where(Share.dataset_id == dataset_id)
        if user_id:
            query = query.where(
                (Share.shared_by == user_id) | (Share.shared_with == user_id)
            )
        
        result = await self.db.execute(query.order_by(Share.created_at.desc()))
        return list(result.scalars().all())

    async def revoke_share(self, share_id: int, user: User) -> bool:
        """Revoke a share (must be creator)"""
        result = await self.db.execute(
            select(Share).where(Share.id == share_id)
        )
        share = result.scalar_one_or_none()
        
        if not share or share.shared_by != user.id:
            return False
        
        share.is_active = False
        await self.db.commit()
        return True

    # Activity methods
    async def get_activity_feed(
        self,
        dataset_id: Optional[int] = None,
        user_id: Optional[int] = None,
        limit: int = 50,
    ) -> List[Activity]:
        """Get activity feed"""
        query = select(Activity)
        
        if dataset_id:
            query = query.where(Activity.dataset_id == dataset_id)
        if user_id:
            query = query.where(Activity.user_id == user_id)
        
        query = query.order_by(Activity.created_at.desc()).limit(limit)
        
        result = await self.db.execute(query)
        return list(result.scalars().all())
