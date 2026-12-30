"""An officer's own profile: photo, name, contact details and password.

Every address here works on the signed-in account only. Username and role are not in it, because
they decide what an officer can do.
"""

import base64
import io
import re
from typing import Annotated

import av
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.security import verify_password
from app.db import utcnow
from app.deps import CurrentUser, DbSession
from app.models import User
from app.routers.auth import count_wrong_password, to_user_out, too_many_attempts
from app.schemas import PasswordChange, ProfileChange, ProfileOut
from app.services import audit, passwords

router = APIRouter(prefix="/api/profile", tags=["profile"])

MAX_PHOTO_BYTES = 300 * 1024
MAX_PHOTO_SIDE = 1024
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
PHONE = re.compile(r"\+?[0-9][0-9 ()-]{5,19}")


def _profile(user: User) -> ProfileOut:
    return ProfileOut(
        **to_user_out(user).model_dump(), designation=user.designation or "",
        email=user.email or "", phone=user.phone or "", created_at=user.created_at,
        last_login_at=user.last_login_at,
    )


@router.get("", response_model=ProfileOut)
def read_profile(user: CurrentUser):
    """The signed-in officer's own details."""
    return _profile(user)


@router.patch("", response_model=ProfileOut)
def change_profile(body: ProfileChange, request: Request, db: DbSession, user: CurrentUser):
    """Change your own name and contact details."""
    new = {"full_name": " ".join(body.full_name.split()),
           "designation": " ".join(body.designation.split()),
           "email": body.email.strip(), "phone": body.phone.strip()}
    if len(new["full_name"]) < 2 or not new["full_name"].isprintable():
        raise HTTPException(422, "Enter your full name.")
    if new["email"] and not EMAIL.fullmatch(new["email"]):
        raise HTTPException(422, "The email address is not complete.")
    if new["phone"] and not PHONE.fullmatch(new["phone"]):
        raise HTTPException(422, "The phone number may have only digits, spaces, brackets and +.")

    before = {name: getattr(user, name) or "" for name in new}
    changed = [name for name in new if new[name] != before[name]]
    if not changed:
        return _profile(user)
    if "full_name" in changed and db.scalar(select(User.id).where(
        User.id != user.id, func.lower(User.full_name) == new["full_name"].lower()
    )):
        # History shows officers by name, so two people must not look like one.
        raise HTTPException(409, "Another officer already uses this name. Add an initial.")

    for name in changed:
        setattr(user, name, new[name])
    detail: dict = {}
    if "full_name" in changed:
        detail["name"] = {"from": before["full_name"], "to": new["full_name"]}
    if others := [name for name in changed if name != "full_name"]:
        detail["changed"] = ", ".join(others)  # contact details themselves stay out of the trail
    audit.record(db, request, "profile.changed", user_id=user.id, entity_type="user",
                 entity_id=user.username, detail=detail)
    db.commit()
    return _profile(user)


@router.post("/password", status_code=204)
def change_password(body: PasswordChange, request: Request, response: Response, db: DbSession,
                    signed_in: CurrentUser):
    """Change your own password. Ends every session of the account, this one included."""
    current, new = body.current_password.get_secret_value(), body.new_password.get_secret_value()
    if new != body.confirm_password.get_secret_value():
        raise HTTPException(422, "The two new passwords are not the same.")

    # One change or sign-in at a time for this account, on its latest state.
    user = passwords.hold_user(db, signed_in.id)

    def note(success: bool, **detail) -> None:
        audit.record(db, request, "profile.password_changed", user_id=user.id, success=success,
                     entity_type="user", entity_id=user.username, detail=detail)
        db.commit()

    # The same lock as at sign-in, so an unattended screen cannot be used to guess the password.
    if user.locked_until and user.locked_until > utcnow():
        note(False, reason="locked")
        raise too_many_attempts(db)
    if not verify_password(current, user.password_hash):
        count_wrong_password(user)
        note(False, reason="wrong_current_password")
        raise HTTPException(400, "Your current password is not correct.")
    if problem := passwords.problem(user, new):
        raise HTTPException(422, problem)

    note(True, sessions_ended=passwords.replace(db, user, new))
    response.delete_cookie(get_settings().session_cookie_name, path="/")


async def _photo_body(request: Request) -> bytes:
    """Stops reading as soon as it is too large."""
    data = b""
    async for part in request.stream():
        data += part
        if len(data) > MAX_PHOTO_BYTES:
            raise HTTPException(413, "The photo is too large.")
    return data


def _is_photo(data: bytes) -> bool:
    """A real JPEG of a sensible size, whatever the browser calls it."""
    if not data.startswith(b"\xff\xd8\xff"):
        return False
    try:
        with av.open(io.BytesIO(data), format="jpeg_pipe") as image:
            stream = image.streams.video[0]
            if not 0 < max(stream.width, stream.height) <= MAX_PHOTO_SIDE:
                return False
            return next(image.decode(stream), None) is not None
    except (av.FFmpegError, IndexError, ValueError):
        return False


@router.get("/photo")
def read_photo(user: CurrentUser):
    """Your own profile photo."""
    if user.photo is None:
        raise HTTPException(404, "There is no photo.")
    return Response(base64.b64decode(user.photo), media_type="image/jpeg")


@router.post("/photo", response_model=ProfileOut)
def change_photo(request: Request, db: DbSession, user: CurrentUser,
                 data: Annotated[bytes, Depends(_photo_body)]):
    """Set your profile photo. The page sends a small square JPEG."""
    if not _is_photo(data):
        raise HTTPException(422, "This file is not a photo that can be used.")
    user.photo = base64.b64encode(data).decode()
    user.photo_changed_at = utcnow()
    audit.record(db, request, "profile.photo_changed", user_id=user.id, entity_type="user",
                 entity_id=user.username)
    db.commit()
    return _profile(user)


@router.delete("/photo", response_model=ProfileOut)
def remove_photo(request: Request, db: DbSession, user: CurrentUser):
    """Remove your profile photo."""
    if user.photo_changed_at is not None:
        user.photo = None
        user.photo_changed_at = None
        audit.record(db, request, "profile.photo_removed", user_id=user.id, entity_type="user",
                     entity_id=user.username)
        db.commit()
    return _profile(user)
