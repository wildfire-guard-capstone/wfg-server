from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import EventLog


def add(
    session: Session,
    action: str,
    *,
    user_id: int | None = None,
    incident_id: int | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    session.add(EventLog(action=action, user_id=user_id, incident_id=incident_id, details=details))


def list_logs(
    session: Session,
    *,
    incident_id: int | None,
    system_only: bool,
    action: str | None,
    user_id: int | None,
    after: tuple[datetime, int] | None,
    limit: int,
) -> list[EventLog]:
    q = select(EventLog).order_by(EventLog.created_at.desc(), EventLog.id.desc()).limit(limit + 1)
    if incident_id is not None:
        q = q.where(EventLog.incident_id == incident_id)
    elif system_only:
        q = q.where(EventLog.incident_id.is_(None))
    if action is not None:
        q = q.where(EventLog.action == action)
    if user_id is not None:
        q = q.where(EventLog.user_id == user_id)
    if after is not None:
        at, last = after
        q = q.where(
            (EventLog.created_at < at) | ((EventLog.created_at == at) & (EventLog.id < last))
        )
    return list(session.scalars(q))
