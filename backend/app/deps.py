"""Request dependencies: the signed-in user, permission checks and shared filters."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import Permission, permissions_for
from app.core.security import hash_token
from app.db import get_db, utcnow
from app.models import Category, Priority, User, UserSession
from app.services import audit, security_policy

DbSession = Annotated[Session, Depends(get_db)]

MAX_RANGE_DAYS = 366


def current_session(request: Request, db: DbSession) -> UserSession:
    # A page nobody looks at still asks for new alerts. That must not keep an unattended
    # computer signed in. The header can only make a session shorter, never longer.
    return find_session(db, request.cookies, attended=request.headers.get("X-Unattended") != "1")


def find_session(db: Session, cookies: Mapping[str, str], attended: bool = True) -> UserSession:
    """The valid session behind these cookies. Raises 401 when there is none."""
    settings = get_settings()
    not_signed_in = HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to continue.")

    token = cookies.get(settings.session_cookie_name)
    if not token:
        raise not_signed_in

    session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    now = utcnow()
    if session is None or session.revoked_at or session.expires_at <= now:
        raise not_signed_in
    if now - session.last_seen_at > timedelta(minutes=security_policy.current(db)["session_idle_minutes"]):
        session.revoked_at = now
        db.commit()
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Your session timed out. Sign in again."
        )
    if not session.user.is_active:
        raise not_signed_in

    # Written at most once a minute to avoid a database write on every request.
    if attended and now - session.last_seen_at > timedelta(minutes=1):
        session.last_seen_at = now
        db.commit()
    return session


def current_user(session: Annotated[UserSession, Depends(current_session)]) -> User:
    return session.user


CurrentUser = Annotated[User, Depends(current_user)]


def allow(user: User, *needed: Permission) -> None:
    """Raises 403 unless the role has all of these."""
    if user.must_change_password:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Choose your own password before you continue.")
    if not set(needed) <= permissions_for(user.role.name):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role does not have access to this.")


def require(*needed: Permission) -> Callable[[User], User]:
    """Dependency that rejects users whose role lacks any of the given permissions."""

    def check(request: Request, db: DbSession, user: CurrentUser) -> User:
        try:
            allow(user, *needed)
        except HTTPException:
            audit.record(db, request, "access.refused", user_id=user.id, success=False,
                         entity_type="api", entity_id=request.url.path[:64],
                         detail={"reason": "not part of this role"})
            db.commit()
            raise
        return user

    return check


def can(user: User, permission: Permission) -> bool:
    return permission in permissions_for(user.role.name)


@dataclass(frozen=True)
class AlertFilters:
    """The one filter set shared by the dashboard figures and the alert table."""

    start: date
    end: date
    category: Category | None
    priority: Priority | None
    telephone: str | None = None  # station ID
    prison: str | None = None
    block: str | None = None
    facility: str | None = None  # facility ID
    viewer: User | None = None  # whose facilities count. None only for the system itself

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    @property
    def previous(self) -> "AlertFilters":
        """The period of equal length immediately before this one."""
        return replace(
            self, start=self.start - timedelta(days=self.days), end=self.start - timedelta(days=1)
        )

    @property
    def bounds(self) -> tuple[datetime, datetime]:
        """Half-open UTC interval covering whole local days."""
        return local_midnight(self.start), local_midnight(self.end + timedelta(days=1))


def local_midnight(day: date) -> datetime:
    zone = ZoneInfo(get_settings().timezone)
    return datetime.combine(day, time.min, zone).astimezone(timezone.utc)


def local_today() -> date:
    return utcnow().astimezone(ZoneInfo(get_settings().timezone)).date()


def alert_filters(
    user: CurrentUser,
    start: Annotated[date | None, Query(description="First day, local time")] = None,
    end: Annotated[date | None, Query(description="Last day, local time, inclusive")] = None,
    category: Category | None = None,
    priority: Priority | None = None,
    telephone: Annotated[str | None, Query(max_length=32, description="Station ID")] = None,
    prison: Annotated[str | None, Query(max_length=120)] = None,
    block: Annotated[str | None, Query(max_length=80)] = None,
    facility: Annotated[str | None, Query(max_length=32, description="Facility ID")] = None,
) -> AlertFilters:
    last = end or local_today()
    first = start or last - timedelta(days=29)
    if first > last:
        raise HTTPException(422, "The start date must be on or before the end date.")
    if (last - first).days >= MAX_RANGE_DAYS:
        raise HTTPException(422, f"Choose a range of {MAX_RANGE_DAYS} days or fewer.")
    return AlertFilters(first, last, category, priority, telephone, prison, block,
                        facility, user)


Filters = Annotated[AlertFilters, Depends(alert_filters)]
