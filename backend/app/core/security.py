"""Password hashing and opaque session tokens."""

import hashlib
import secrets
from collections.abc import Iterable

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()

# Verified when the username does not exist, so both failures take the same time.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def _matches(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def verify_password(password: str, password_hash: str | None) -> bool:
    """Accepts the password as typed, or without the spaces that copying often adds around it."""
    stored = password_hash or _DUMMY_HASH
    trimmed = password.strip()
    matched = _matches(password, stored) or (
        trimmed not in ("", password) and _matches(trimmed, stored)
    )
    return matched and password_hash is not None


MIN_PASSWORD = 12
EASY_WORDS = ("password", "prison", "admin", "welcome", "letmein", "qwerty", "123456", "abcdef")


def password_problem(password: str, personal: Iterable[str]) -> str | None:
    """Why this may not be a new password, in words for the officer. None when it is fine.

    `personal` holds words others can guess, such as the username. The profile page shows the
    same rules while typing (frontend/src/lib/password.ts).
    """
    if password != password.strip() or not password.isprintable():
        return "The new password may not start or end with a space or contain hidden characters."
    if len(password) < MIN_PASSWORD:
        return f"The new password needs at least {MIN_PASSWORD} characters."
    if not (any(c.isupper() for c in password) and any(c.islower() for c in password)):
        return "The new password needs a capital and a small letter."
    if not any(c.isdigit() for c in password):
        return "The new password needs a number."
    if all(c.isalnum() or c.isspace() for c in password):
        return "The new password needs a symbol, such as ! or #."
    lowered = password.lower()
    if any(len(word) >= 4 and word.lower() in lowered for word in personal):
        return "The new password may not contain your name or username."
    if any(word in lowered for word in EASY_WORDS) or len(set(lowered)) < 6:
        return "The new password is too easy to guess. Avoid common words and repeated characters."
    return None


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Only this digest is stored, so a database leak does not expose live sessions."""
    return hashlib.sha256(token.encode()).hexdigest()
