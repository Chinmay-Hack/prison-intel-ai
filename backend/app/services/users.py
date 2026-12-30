"""Officer accounts. Only administrators manage them, and nobody manages their own.

Accounts are never deleted, because the history names the people who acted.
"""

from fastapi import Request
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.permissions import ADMINISTRATOR
from app.core.security import hash_password, password_problem
from app.db import utcnow
from app.models import Facility, Role, User, UserSession
from app.services import audit, passwords
from app.services.reviews import Refused


def _log(db: Session, request: Request, actor: User, user: User, action: str, **detail) -> None:
    audit.record(db, request, f"user.{action}", user_id=actor.id, entity_type="user",
                 entity_id=user.username, detail=detail)


def hold(db: Session, actor: User, user_id: int) -> User:
    """The account to change. Administrators are held as well, so the last one cannot vanish."""
    if user_id == actor.id:
        raise Refused(403, "You cannot change your own account here. "
                           "Another administrator has to do it.")
    db.scalars(select(User).join(User.role).where(Role.name == ADMINISTRATOR)
               .order_by(User.id).with_for_update(of=User)
               .execution_options(populate_existing=True)).all()
    # The person acting may have lost the right while this request waited.
    if not actor.is_active or actor.role.name != ADMINISTRATOR:
        raise Refused(403, "Your role does not have access to this.")
    user = passwords.hold_user(db, user_id)
    if user is None:
        raise Refused(404, "There is no account with that ID.")
    return user


def _end_sessions(db: Session, user: User) -> int:
    return db.execute(
        update(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    ).rowcount


def _role(db: Session, name: str) -> Role:
    role = db.scalar(select(Role).where(Role.name == name))
    if role is None:
        raise Refused(422, "Choose one of the listed roles.")
    return role


def _facilities(db: Session, everywhere: bool, codes: list[str]) -> list[Facility]:
    if everywhere:
        return []
    wanted = {code.strip().upper() for code in codes}
    found = list(db.scalars(select(Facility).where(Facility.code.in_(wanted))))
    if not wanted or len(found) != len(wanted):
        raise Refused(422, "Choose at least one facility from the list, or all facilities.")
    return found


def _check_name(db: Session, name: str, besides: int | None = None) -> None:
    if len(name) < 2 or not name.isprintable():
        raise Refused(422, "Enter the person's full name.")
    taken = db.scalar(select(User.id).where(
        func.lower(User.full_name) == name.lower(), User.id != (besides or 0)))
    if taken:
        raise Refused(409, "Another officer already uses this name. Add an initial.")


def create(db: Session, request: Request, actor: User, *, username: str, full_name: str, role: str,
           all_facilities: bool, facility_codes: list[str], password: str) -> User:
    if db.scalar(select(User.id).where(User.username == username)):
        raise Refused(409, "This username is already taken.")
    _check_name(db, full_name)
    if problem := password_problem(password, [username, *full_name.split()]):
        raise Refused(422, problem)
    places = _facilities(db, all_facilities, facility_codes)
    user = User(username=username, full_name=full_name, role=_role(db, role),
                password_hash=hash_password(password), all_facilities=all_facilities,
                facilities=places, must_change_password=True)
    db.add(user)
    db.flush()
    _log(db, request, actor, user, "created", role=role, facilities=_places(user))
    return user


def _places(user: User) -> str:
    return "all" if user.all_facilities else ", ".join(sorted(f.code for f in user.facilities))


def change(db: Session, request: Request, actor: User, user: User, *, full_name: str, role: str,
           all_facilities: bool, facility_codes: list[str]) -> None:
    before = {"name": user.full_name, "role": user.role.name, "facilities": _places(user)}
    _check_name(db, full_name, user.id)
    places = _facilities(db, all_facilities, facility_codes)
    user.full_name, user.role = full_name, _role(db, role)
    user.all_facilities, user.facilities = all_facilities, places
    after = {"name": full_name, "role": role, "facilities": _places(user)}
    changed = {key: {"from": before[key], "to": value}
               for key, value in after.items() if before[key] != value}
    if not changed:
        raise Refused(409, "Nothing was changed.")
    if changed.keys() & {"role", "facilities"}:
        # Pages that are still open must not go on showing what the person may no longer see.
        changed["sessions_ended"] = _end_sessions(db, user)
    _log(db, request, actor, user, "changed", **changed)


def set_active(db: Session, request: Request, actor: User, user: User, active: bool) -> None:
    if user.is_active == active:
        raise Refused(409, "The account is already active." if active
                      else "The account is already switched off.")
    user.is_active = active
    if active:
        user.failed_logins, user.locked_until = 0, None
        _log(db, request, actor, user, "activated")
    else:
        _log(db, request, actor, user, "deactivated", sessions_ended=_end_sessions(db, user))


def set_password(db: Session, request: Request, actor: User, user: User, password: str) -> None:
    """A password for somebody who forgot theirs. They must choose their own at once."""
    if problem := passwords.problem(user, password):
        raise Refused(422, problem)
    ended = passwords.replace(db, user, password)
    user.must_change_password = True
    _log(db, request, actor, user, "password_set", sessions_ended=ended)
