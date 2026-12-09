"""Persistent user notifications and ownership-scoped activity history."""
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from auth import current_user
from db import ActivityEvent, Notification, User, get_db

router = APIRouter(prefix="/api/v1", tags=["notifications and activity"])


def record_user_event(
    db: Session,
    user_id: int,
    category: str,
    action: str,
    target: str,
    detail: str,
    notify_title: str | None = None,
    notify_message: str | None = None,
) -> None:
    """Append an owner-scoped activity event and optional persistent notification in the active transaction."""
    now = datetime.now(timezone.utc)
    db.add(
        ActivityEvent(
            user_id=user_id,
            category=category[:32],
            action=action[:64],
            target=target[:128],
            detail=detail[:255],
            created_at=now,
        )
    )
    if notify_title and notify_message:
        db.add(
            Notification(
                user_id=user_id,
                kind=category[:32],
                title=notify_title[:120],
                message=notify_message[:500],
                created_at=now,
            )
        )


@router.get("/notifications")
def list_notifications(
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    unread_only: bool = Query(False),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    unread_count = (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        )
        or 0
    )
    query = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    rows = list(db.scalars(query.order_by(Notification.id.desc()).offset(offset).limit(limit)))
    return {
        "unread_count": unread_count,
        "items": [
            {
                "id": n.id,
                "kind": n.kind,
                "title": n.title,
                "message": n.message,
                "read": n.read_at is not None,
                "read_at": n.read_at,
                "created_at": n.created_at,
            }
            for n in rows
        ],
    }


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    row = db.scalar(select(Notification).where(Notification.id == notification_id, Notification.user_id == user.id))
    if not row:
        raise HTTPException(404, "Notification not found")
    if row.read_at is None:
        row.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(row)
    return {"id": row.id, "read": True, "read_at": row.read_at}


@router.post("/notifications/read-all")
def mark_all_notifications_read(user: User = Depends(current_user), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    updated = 0
    for row in db.scalars(
        select(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    ):
        row.read_at = now
        updated += 1
    if updated:
        db.commit()
    return {"marked_read": updated}


@router.get("/activity")
def list_activity(
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    category: Literal["all", "domain", "dns", "security", "api"] = Query("all"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    query = select(ActivityEvent).where(ActivityEvent.user_id == user.id)
    if category != "all":
        query = query.where(ActivityEvent.category == category)
    rows = list(db.scalars(query.order_by(ActivityEvent.id.desc()).offset(offset).limit(limit)))
    return [
        {
            "id": a.id,
            "category": a.category,
            "action": a.action,
            "target": a.target,
            "detail": a.detail,
            "created_at": a.created_at,
        }
        for a in rows
    ]
