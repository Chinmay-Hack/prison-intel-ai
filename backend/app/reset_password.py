"""Set a new password for an administrator who cannot sign in any more.

Usage, in a PowerShell window on the computer that runs the backend:
    python -m app.reset_password --username NAME

It asks for the password without showing it. There is no option to pass one, because it would
stay in the command history. No web address leads here.
"""

import argparse
import getpass
import sys
import warnings

from sqlalchemy import URL, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import SessionLocal, engine
from app.models import User
from app.services import audit, passwords

ADMINISTRATOR = "administrator"
THIS_COMPUTER = {"localhost", "127.0.0.1", "::1"}
TRIES = 3


class Refused(Exception):
    """The message is shown. The reason goes to the audit trail."""

    def __init__(self, message: str, reason: str, account: str | None = None):
        super().__init__(message)
        self.reason, self.account = reason, account


def is_local(url: URL) -> bool:
    if url.get_backend_name() == "sqlite":
        return True
    named = url.query.get("host", ())
    hosts = [url.host, *([named] if isinstance(named, str) else named)]
    given = [host for host in hosts if host]
    return bool(given) and all(host.lower() in THIS_COMPUTER for host in given)


def _record(db: Session, success: bool, account: str | None, **detail) -> None:
    try:
        operator = getpass.getuser()
    except (OSError, KeyError, ImportError):
        operator = "unknown"
    audit.record(db, None, "profile.password_reset", success=success,
                 entity_type="user" if account else None, entity_id=account,
                 detail={"method": "local command", "computer_account": operator, **detail})
    db.commit()


def _check_account(user: User | None) -> User:
    # A name that does not exist is not recorded: people sometimes type a password there.
    if user is None:
        raise Refused("There is no account with that username.", "unknown_account")
    if user.role.name != ADMINISTRATOR:
        raise Refused(f"{user.username} is not an administrator. Only administrator passwords "
                      "can be reset here.", "not_an_administrator", user.username)
    if not user.is_active:
        raise Refused(f"The account {user.username} is switched off.", "inactive", user.username)
    return user


def _ask_hidden(prompt: str) -> str:
    with warnings.catch_warnings():
        # Python would otherwise fall back to showing what is typed.
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(prompt)


def _ask_password(user: User) -> str:
    for _ in range(TRIES):
        new = _ask_hidden("New password (not shown while typing): ")
        problem = passwords.problem(user, new)
        if problem is None and _ask_hidden("The same password again: ") != new:
            problem = "The two passwords are not the same."
        if problem is None:
            return new
        print(problem)
    raise Refused("No suitable password was given.", "no_suitable_password", user.username)


def reset(username: str) -> None:
    with SessionLocal() as db:
        user = _check_account(
            db.scalar(select(User).where(User.username == username.strip().lower()))
        )
    print("\nThis replaces the password of:")
    print(f"  Username  {user.username}\n  Name      {user.full_name}\n  Role      {user.role.label}")
    print("Every device signed in to this account is signed out. Press Ctrl+C to stop.\n")
    if input(f"Type the username {user.username} again to go on: ").strip() != user.username:
        raise Refused("That is not the same username.", "not_confirmed", user.username)

    print("\nAt least 12 characters, with a capital, a small letter, a number and a symbol.")
    new = _ask_password(user)
    with SessionLocal() as db:
        # Checked again, because the account may have changed while somebody was typing.
        user = _check_account(passwords.hold_user(db, user.id))
        if problem := passwords.problem(user, new):
            raise Refused(problem, "no_suitable_password", user.username)
        ended = passwords.replace(db, user, new)
        _record(db, True, user.username, sessions_ended=ended)
    print(f"\nThe password of {user.username} was changed. Sessions ended: {ended}.")
    print("Sign in with the new password. The reset is noted in the audit trail.")


def _has_window() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _reset_or_record(username: str) -> int:
    try:
        reset(username)
        return 0
    except Refused as refusal:
        with SessionLocal() as db:
            _record(db, False, refusal.account, reason=refusal.reason)
        print(f"Nothing changed. {refusal}")
        return 1


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.reset_password", allow_abbrev=False,
        description="Set a new password for an administrator, on this computer only.",
    )
    parser.add_argument("--username", required=True, help="the administrator account to reset")
    options = parser.parse_args(arguments)

    if not is_local(engine.url):
        print("Nothing changed. The database is on another computer. Run this command there.")
        return 1
    if not _has_window():
        print("Nothing changed. Run this in a normal PowerShell window, so typing can be hidden.")
        return 1
    try:
        return _reset_or_record(options.username)
    except (KeyboardInterrupt, EOFError):
        print("\nNothing changed. Stopped.")
    except getpass.GetPassWarning:
        print("Nothing changed. This window cannot hide what is typed. Use PowerShell.")
    except SQLAlchemyError:
        # Its text can hold stored values, so it is not shown.
        print("Nothing changed. The database does not answer or is not set up. Is Docker running?")
    return 1


if __name__ == "__main__":
    sys.exit(main())
