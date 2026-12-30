"""Saving a new password. Used by Change password and by the local reset command."""

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.security import hash_password, password_problem, verify_password
from app.db import utcnow
from app.models import User, UserSession


def hold_user(db: Session, user_id: int) -> User | None:
    """The latest state of the account. Sign-ins and other changes wait until commit."""
    return db.scalar(select(User).where(User.id == user_id).with_for_update(of=User)
                     .execution_options(populate_existing=True))


def problem(user: User, new: str) -> str | None:
    """Why this may not be the new password of this account. None when it is fine."""
    if verify_password(new, user.password_hash):
        return "The new password must be different from the current one."
    return password_problem(new, [user.username, *user.full_name.split()])


def replace(db: Session, user: User, new: str) -> int:
    """Stores the hash, lifts a sign-in lock and ends every session. Returns how many ended.

    The caller checks the password, records the event and commits.
    """
    user.password_hash = hash_password(new)
    user.failed_logins = 0
    user.locked_until = None
    user.must_change_password = False
    return db.execute(
        update(UserSession)
        .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    ).rowcount
