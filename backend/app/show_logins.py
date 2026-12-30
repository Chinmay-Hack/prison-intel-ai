"""Print the local demo accounts with their password.

Usage: python -m app.show_logins
"""

import sys

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.permissions import ROLE_DEFINITIONS
from app.core.security import verify_password
from app.db import SessionLocal
from app.models import User
from app.seed import DEMO_USERS


def main() -> None:
    settings = get_settings()
    if settings.is_production:
        sys.exit("Demo accounts do not exist in production.")
    if not settings.demo_user_password:
        sys.exit("DEMO_USER_PASSWORD is empty. Run `python -m app.setup_env` first.")

    hashes: dict[str, str] = {}
    try:
        with SessionLocal() as db:
            hashes = {name: stored for name, stored in db.execute(
                select(User.username, User.password_hash)).tuples()}
    except SQLAlchemyError:
        print("The database does not answer, so passwords changed in the app are not marked.")

    print(f"\n{'USERNAME':<16}{'ROLE':<22}PASSWORD")
    for username, _, role in DEMO_USERS:
        stored = hashes.get(username)
        same = stored is None or verify_password(settings.demo_user_password, stored)
        shown = settings.demo_user_password if same else "(changed by the officer)"
        print(f"{username:<16}{ROLE_DEFINITIONS[role]['label']:<22}{shown}")
    print("\nSign in at http://localhost:5173\n")


if __name__ == "__main__":
    main()
