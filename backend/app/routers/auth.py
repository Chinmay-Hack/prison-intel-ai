"""Sign in, sign out and the current user."""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from app.core.config import get_settings
from app.core.permissions import permissions_for
from app.core.security import hash_token, new_session_token, verify_password
from app.db import utcnow
from app.deps import CurrentUser, DbSession, current_session
from app.models import User, UserSession
from app.schemas import LoginRequest, UserOut
from app.services import audit, scope, security_policy

router = APIRouter(prefix="/api/auth", tags=["auth"])


def to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role.name,
        role_label=user.role.label,
        permissions=sorted(permissions_for(user.role.name)),
        is_demo=user.is_demo,
        photo_changed_at=user.photo_changed_at,
        must_change_password=bool(user.must_change_password),
        all_facilities=scope.facility_ids(user) is None,
        facilities=[facility.name for facility in user.facilities],
    )


def count_wrong_password(user: User) -> None:
    """Locks the account after too many in a row. The caller commits."""
    policy = security_policy.current(object_session(user))
    user.failed_logins += 1
    if user.failed_logins >= policy["max_failed_logins"]:
        user.locked_until = utcnow() + timedelta(minutes=policy["lockout_minutes"])
        user.failed_logins = 0


def too_many_attempts(db: Session) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        f"Too many failed attempts. Try again in {security_policy.current(db)['lockout_minutes']} minutes.",
    )


@router.post("/login", response_model=UserOut)
def login(body: LoginRequest, request: Request, response: Response, db: DbSession):
    settings = get_settings()
    now = utcnow()
    username = body.username.strip().lower()
    # Held until commit, so a sign-in with the old password cannot slip past a password change,
    # and wrong passwords sent at the same moment are all counted.
    user = db.scalar(select(User).where(User.username == username).with_for_update(of=User))

    if user and user.locked_until and user.locked_until > now:
        audit.record(db, request, "auth.login", user_id=user.id, success=False,
                     detail={"reason": "locked"})
        db.commit()
        raise too_many_attempts(db)

    password_ok = verify_password(body.password, user.password_hash if user else None)
    if not user or not password_ok or not user.is_active:
        if user:
            count_wrong_password(user)
        audit.record(db, request, "auth.login", user_id=user.id if user else None, success=False,
                     detail={"reason": "invalid_credentials"})
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect username or password.")

    token = new_session_token()
    hours = security_policy.current(db)["session_hours"]
    db.add(
        UserSession(
            token_hash=hash_token(token),
            user_id=user.id,
            expires_at=now + timedelta(hours=hours),
            ip_address=audit.client_ip(request),
            user_agent=(request.headers.get("user-agent") or "")[:255],
        )
    )
    user.failed_logins = 0
    user.locked_until = None
    user.last_login_at = now
    audit.record(db, request, "auth.login", user_id=user.id)
    db.commit()

    response.set_cookie(
        settings.session_cookie_name, token,
        max_age=hours * 3600,
        httponly=True, samesite="strict", secure=settings.cookie_secure, path="/",
    )
    return to_user_out(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    db: DbSession,
    session: Annotated[UserSession, Depends(current_session)],
):
    session.revoked_at = utcnow()
    audit.record(db, request, "auth.logout", user_id=session.user_id)
    db.commit()
    response.delete_cookie(get_settings().session_cookie_name, path="/")


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return to_user_out(user)
