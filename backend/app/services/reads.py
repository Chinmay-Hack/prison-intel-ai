"""Which alerts each user has seen. Kept apart from the alerts, so looking never changes one."""

from collections.abc import Sequence

from sqlalchemy import ColumnElement, Select, exists, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from app.models import Alert, AlertRead, AlertStatus, User

INSERT = {"postgresql": postgresql.insert, "sqlite": sqlite.insert}


def has_read(user: User) -> ColumnElement[bool]:
    return exists().where(AlertRead.alert_id == Alert.id, AlertRead.user_id == user.id)


def unread_among(db: Session, user: User, alerts: Sequence[Alert]) -> set[int]:
    waiting = {alert.id for alert in alerts if alert.status == AlertStatus.PENDING}
    return waiting - set(db.scalars(select(AlertRead.alert_id).where(
        AlertRead.user_id == user.id, AlertRead.alert_id.in_(waiting))))


def mark(db: Session, user: User, seen: Select) -> None:
    """`seen` selects alert ids. Two open pages may send the same ones at the same moment."""
    rows = [{"user_id": user.id, "alert_id": alert_id}
            for alert_id in db.scalars(seen.where(~has_read(user)))]
    if rows:
        insert = INSERT[db.get_bind().dialect.name]
        db.execute(insert(AlertRead).on_conflict_do_nothing(), rows)
