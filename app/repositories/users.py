from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.models.enums import UserRole

LOCK_AFTER = 5


def by_login_id(session: Session, login_id: str) -> User | None:
    return session.scalar(select(User).where(func.lower(User.login_id) == login_id.lower()))


def is_locked(user: User) -> bool:
    return user.failed_login_count >= LOCK_AFTER


def is_revoked(user: User) -> bool:
    return user.deleted_at is not None


def list_users(
    session: Session,
    *,
    role: UserRole | None,
    admin_area_id: int | None,
    include_deleted: bool,
    after_id: int | None,
    limit: int,
) -> list[User]:
    q = select(User).order_by(User.id).limit(limit + 1)
    if role is not None:
        q = q.where(User.role == role)
    if admin_area_id is not None:
        q = q.where(User.admin_area_id == admin_area_id)
    if not include_deleted:
        q = q.where(User.deleted_at.is_(None))
    if after_id is not None:
        q = q.where(User.id > after_id)
    return list(session.scalars(q))


def other_commanders(session: Session, admin_area_id: int, except_id: int) -> int:
    return session.scalar(
        select(func.count())
        .select_from(User)
        .where(
            User.role == UserRole.COMMANDER,
            User.admin_area_id == admin_area_id,
            User.deleted_at.is_(None),
            User.id != except_id,
        )
    )
