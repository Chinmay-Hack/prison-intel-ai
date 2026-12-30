"""Changes to stored data that run once per database, in this order.

New tables and columns are added by app.db.create_schema before this. A step here must work on
PostgreSQL and SQLite, lose nothing, and never be edited or renamed after it has been used: add a
new one instead. Each runs together with its entry in `schema_migrations`, or not at all.
"""

import logging
from collections.abc import Callable

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.permissions import ROLE_DEFINITIONS
from app.models import Role, SchemaMigration, Telephone, User

logger = logging.getLogger("uvicorn.error")


def facilities_from_telephones(db: Session) -> None:
    """Prisons used to be only a name on each telephone."""
    from app.services import facilities

    for phone in db.scalars(select(Telephone).where(Telephone.facility_id.is_(None))
                            .order_by(Telephone.id)):
        phone.facility_id = facilities.named(db, phone.prison, phone.is_demo).id


def facilities_for_people_and_records(db: Session) -> None:
    """Accounts from before facilities limited anything keep the access they had."""
    from app.services import facilities

    for name, role in ROLE_DEFINITIONS.items():
        db.execute(update(Role).where(Role.name == name)
                   .values(label=role["label"], description=role["description"]))
    db.execute(update(User).where(User.all_facilities.is_(None)).values(all_facilities=True))
    facilities.link_records(db)


def access_numbers_for_telephones(db: Session) -> None:
    """Visitors used to join with a link. Every telephone now has a number of its own."""
    from app.services import access_numbers

    for phone in db.scalars(select(Telephone).where(Telephone.access_digest.is_(None))
                            .order_by(Telephone.id)):
        access_numbers.give(db, phone)


STEPS: tuple[tuple[str, Callable[[Session], None]], ...] = (
    ("0001_facilities_from_telephones", facilities_from_telephones),
    ("0002_facilities_for_people_and_records", facilities_for_people_and_records),
    ("0003_access_numbers_for_telephones", access_numbers_for_telephones),
)


def run_pending(db: Session) -> list[str]:
    done = set(db.scalars(select(SchemaMigration.name)))
    pending = [(name, step) for name, step in STEPS if name not in done]
    for name, step in pending:
        step(db)
        db.add(SchemaMigration(name=name))
        db.commit()
        logger.info("Database step %s is done", name)
    return [name for name, _ in pending]
