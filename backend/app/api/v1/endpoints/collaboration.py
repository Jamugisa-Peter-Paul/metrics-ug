from fastapi import APIRouter, Depends, HTTPException, status, Form
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.api.deps import get_current_user
from app.services.collaboration_service import CollaborationService
from typing import Optional
from pydantic import BaseModel
from datetime import datetime

router = APIRouter()


# Pydantic models for request bodies
class CommentCreate(BaseModel):
    dataset_id: int
    content: str
    parent_id: Optional[int] = None


class AnnotationCreate(BaseModel):
    dataset_id: int
    annotation_type: str
    content: str
    metadata: Optional[dict] = None


class ShareCreate(BaseModel):
    dataset_id: int
    shared_with_id: Optional[int] = None  # None for public share
    permission: str = "view"
    message: Optional[str] = None
    expires_at: Optional[datetime] = None


# Comment endpoints
@router.post("/comments", summary="Add comment to dataset")
async def create_comment(
    body: CommentCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Add a comment to a dataset. Supports threaded comments via parent_id."""
    svc = CollaborationService(db)
    try:
        comment = await svc.create_comment(
            dataset_id=body.dataset_id,
            user=current_user,
            content=body.content,
            parent_id=body.parent_id,
        )
        return {
            "id": comment.id,
            "dataset_id": comment.dataset_id,
            "user_id": comment.user_id,
            "content": comment.content,
            "created_at": comment.created_at.isoformat(),
            "parent_id": comment.parent_id,
        }
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/comments/{dataset_id}", summary="Get dataset comments")
async def get_comments(
    dataset_id: int,
    limit: int = 100,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    """Get all comments for a dataset."""
    svc = CollaborationService(db)
    try:
        comments = await svc.get_comments(dataset_id=dataset_id, limit=limit, offset=offset)
        return [
            {
                "id": c.id,
                "user_id": c.user_id,
                "content": c.content,
                "created_at": c.created_at.isoformat(),
                "parent_id": c.parent_id,
            }
            for c in comments
        ]
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/comments/{comment_id}", summary="Delete comment")
async def delete_comment(
    comment_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Delete your own comment."""
    svc = CollaborationService(db)
    success = await svc.delete_comment(comment_id=comment_id, user=current_user)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found or unauthorized")
    return {"status": "deleted"}


# Annotation endpoints
@router.post("/annotations", summary="Add annotation to dataset")
async def create_annotation(
    body: AnnotationCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Add an annotation to a dataset. Types: tag, note, issue, suggestion."""
    svc = CollaborationService(db)
    try:
        annotation = await svc.create_annotation(
            dataset_id=body.dataset_id,
            user=current_user,
            annotation_type=body.annotation_type,
            content=body.content,
            metadata=body.metadata,
        )
        return {
            "id": annotation.id,
            "dataset_id": annotation.dataset_id,
            "annotation_type": annotation.annotation_type,
            "content": annotation.content,
            "created_at": annotation.created_at.isoformat(),
        }
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/annotations/{dataset_id}", summary="Get dataset annotations")
async def get_annotations(
    dataset_id: int,
    annotation_type: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """Get all annotations for a dataset, optionally filtered by type."""
    svc = CollaborationService(db)
    try:
        annotations = await svc.get_annotations(
            dataset_id=dataset_id, annotation_type=annotation_type
        )
        return [
            {
                "id": a.id,
                "user_id": a.user_id,
                "annotation_type": a.annotation_type,
                "content": a.content,
                "created_at": a.created_at.isoformat(),
            }
            for a in annotations
        ]
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# Share endpoints
@router.post("/share", summary="Share dataset with user or publicly")
async def share_dataset(
    body: ShareCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Share a dataset with another user or publicly. Permissions: view, comment, edit."""
    svc = CollaborationService(db)
    try:
        share = await svc.share_dataset(
            dataset_id=body.dataset_id,
            user=current_user,
            shared_with_id=body.shared_with_id,
            permission=body.permission,
            message=body.message,
            expires_at=body.expires_at,
        )
        return {
            "id": share.id,
            "dataset_id": share.dataset_id,
            "shared_with": share.shared_with,
            "permission": share.permission,
            "created_at": share.created_at.isoformat(),
        }
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/shares", summary="Get shares for dataset or user")
async def get_shares(
    dataset_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Get all active shares for a dataset or user."""
    svc = CollaborationService(db)
    try:
        shares = await svc.get_shares(
            dataset_id=dataset_id,
            user_id=current_user.id if not dataset_id else None,
        )
        return [
            {
                "id": s.id,
                "dataset_id": s.dataset_id,
                "shared_by": s.shared_by,
                "shared_with": s.shared_with,
                "permission": s.permission,
                "created_at": s.created_at.isoformat(),
            }
            for s in shares
        ]
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/shares/{share_id}", summary="Revoke share")
async def revoke_share(
    share_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Revoke a share you created."""
    svc = CollaborationService(db)
    success = await svc.revoke_share(share_id=share_id, user=current_user)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Share not found or unauthorized")
    return {"status": "revoked"}


# Activity feed
@router.get("/activity", summary="Get collaboration activity feed")
async def get_activity(
    dataset_id: Optional[int] = None,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Get activity feed for a dataset or user's activities."""
    svc = CollaborationService(db)
    try:
        activities = await svc.get_activity_feed(
            dataset_id=dataset_id,
            user_id=current_user.id if not dataset_id else None,
            limit=limit,
        )
        return [
            {
                "id": a.id,
                "dataset_id": a.dataset_id,
                "user_id": a.user_id,
                "activity_type": a.activity_type,
                "description": a.description,
                "created_at": a.created_at.isoformat(),
            }
            for a in activities
        ]
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
