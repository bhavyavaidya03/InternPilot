from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.automation import Notification


def create_notification(
    db: Session,
    *,
    user_id: str,
    kind: str,
    title: str,
    message: str,
    resource_type: str | None = None,
    resource_id: str | None = None,
) -> Notification:
    """Create a persistent user notification."""
    notif = Notification(
        user_id=user_id,
        kind=kind,
        title=title[:200],
        message=message,
        resource_type=resource_type,
        resource_id=resource_id,
    )
    db.add(notif)
    db.flush()
    return notif


def list_notifications(
    db: Session,
    *,
    user_id: str,
    unread_only: bool = False,
    limit: int = 50,
) -> list[Notification]:
    stmt = (
        select(Notification)
        .where(Notification.user_id == user_id)
        .order_by(Notification.created_at.desc())
        .limit(limit)
    )
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    return list(db.scalars(stmt).all())


def count_unread_notifications(db: Session, user_id: str) -> int:
    return (
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
        )
        or 0
    )


def mark_notification_read(db: Session, *, user_id: str, notification_id: str) -> Notification:
    notif = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
    )
    if notif is None:
        raise ValueError("Notification not found")
    notif.is_read = True
    db.commit()
    db.refresh(notif)
    return notif


def mark_all_notifications_read(db: Session, *, user_id: str) -> int:
    res = db.execute(
        update(Notification)
        .where(Notification.user_id == user_id, Notification.is_read.is_(False))
        .values(is_read=True)
    )
    db.commit()
    return int(res.rowcount or 0)
