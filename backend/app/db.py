"""Database engine, session factory and declarative base."""

from collections.abc import Iterable, Iterator
from datetime import datetime, timezone

from sqlalchemy import (
    Connection, DateTime, Enum, Table, create_engine, event, inspect, text, update,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import TypeDecorator

from app.core.config import BACKEND_DIR, get_settings


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Timezone-aware UTC datetimes on PostgreSQL and on SQLite (which drops the offset)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Naive datetimes are not allowed; use utcnow().")
        return value.astimezone(timezone.utc)

    def process_result_value(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class Base(DeclarativeBase):
    pass


def _make_engine(url: str):
    if not url.startswith("sqlite"):
        return create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 5})

    (BACKEND_DIR / "storage").mkdir(parents=True, exist_ok=True)
    sqlite_engine = create_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(sqlite_engine, "connect")
    def _enforce_foreign_keys(dbapi_connection, _record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    return sqlite_engine


engine = _make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def create_schema() -> None:
    """Create missing tables and bring an older database up to date without losing data.

    `create_all` never changes an existing table, so new columns must be nullable.
    """
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        # Read the layout on this same connection: another one would wait for our own locks.
        inspector = inspect(connection)
        for table in Base.metadata.sorted_tables:
            _add_missing_columns(connection, inspector, table)
            _make_room_for_encryption(connection, inspector, table)
            _allow_new_enum_values(connection, inspector, table)
        _protect_history(connection)
    from app.migrations import run_pending

    with SessionLocal() as session:
        run_pending(session)


def _add_missing_columns(connection: Connection, inspector, table: Table) -> None:
    quote = connection.dialect.identifier_preparer.quote
    present = {column["name"] for column in inspector.get_columns(table.name)}
    missing = [column for column in table.columns if column.name not in present]
    for column in missing:
        kind = column.type.compile(connection.dialect)
        target = next((key.column for key in column.foreign_keys), None)
        points_at = (
            f" REFERENCES {quote(target.table.name)} ({quote(target.name)})"
            if target is not None else ""
        )
        allowed = ""
        if isinstance(column.type, Enum) and column.type.create_constraint:
            values = ", ".join(f"'{value}'" for value in column.type.enums)
            allowed = f" CONSTRAINT {column.type.name} CHECK ({column.name} IN ({values}))"
        connection.execute(text(
            f"ALTER TABLE {quote(table.name)} ADD COLUMN {quote(column.name)} "
            f"{kind}{allowed}{points_at}"
        ))
    for index in table.indexes:
        if any(column in missing for column in index.columns):
            index.create(connection)


def _make_room_for_encryption(connection: Connection, inspector, table: Table) -> None:
    """Encrypted lists are text. PostgreSQL would refuse them in the JSON columns of old tables."""
    from app.core.crypto import SealedJSON

    if connection.dialect.name != "postgresql":
        return  # SQLite stores text in any column
    present = {column["name"]: str(column["type"]) for column in inspector.get_columns(table.name)}
    for column in table.columns:
        if isinstance(column.type, SealedJSON) and present.get(column.name, "").startswith("JSON"):
            connection.execute(text(
                f"ALTER TABLE {table.name} ALTER COLUMN {column.name} TYPE TEXT "
                f"USING {column.name}::text"
            ))


def _allow_new_enum_values(connection: Connection, inspector, table: Table) -> None:
    """Enums are text with a CHECK rule. An older rule rejects values added since."""
    rules = {rule["name"]: rule["sqltext"] for rule in inspector.get_check_constraints(table.name)}
    for column in table.columns:
        if not isinstance(column.type, Enum) or column.type.name not in rules:
            continue
        name, values = column.type.name, column.type.enums
        if all(f"'{value}'" in rules[name] for value in values):
            continue
        if connection.dialect.name == "sqlite":
            _rebuild_sqlite_table(connection, table)
            return
        allowed = ", ".join(f"'{value}'" for value in values)
        connection.execute(text(
            f"ALTER TABLE {table.name} DROP CONSTRAINT {name}, "
            f"ADD CONSTRAINT {name} CHECK ({column.name} IN ({allowed}))"
        ))


def _rebuild_sqlite_table(connection: Connection, table: Table) -> None:
    """SQLite cannot change a CHECK rule, so copy the rows into a newly created table.

    Only safe for tables no other table points at, which is true of the history tables.
    """
    if any(key.column.table is table for other in Base.metadata.tables.values()
           for key in other.foreign_keys):
        raise RuntimeError(f"{table.name} needs a manual upgrade: other tables refer to it.")
    for index in inspect(connection).get_indexes(table.name):
        connection.execute(text(f"DROP INDEX {index['name']}"))
    connection.execute(text(f"ALTER TABLE {table.name} RENAME TO {table.name}_old"))
    table.create(connection)
    names = ", ".join(column.name for column in table.columns)
    connection.execute(text(
        f"INSERT INTO {table.name} ({names}) SELECT {names} FROM {table.name}_old"
    ))
    connection.execute(text(f"DROP TABLE {table.name}_old"))


def _protect_history(connection: Connection) -> None:
    """Make history append-only in the database, so no code path can quietly rewrite it."""
    from app.models import APPEND_ONLY_TABLES

    message = "History is append-only"
    if connection.dialect.name == "sqlite":
        for table in APPEND_ONLY_TABLES:
            for change in ("UPDATE", "DELETE"):
                connection.execute(text(
                    f"CREATE TRIGGER IF NOT EXISTS keep_{table}_{change.lower()} "
                    f"BEFORE {change} ON {table} BEGIN SELECT RAISE(ABORT, '{message}'); END"
                ))
        return
    connection.execute(text(
        "CREATE OR REPLACE FUNCTION refuse_history_change() RETURNS trigger LANGUAGE plpgsql "
        f"AS $$ BEGIN RAISE EXCEPTION '{message}' USING ERRCODE = 'restrict_violation'; END $$"
    ))
    for table in APPEND_ONLY_TABLES:
        connection.execute(text(
            f"CREATE OR REPLACE TRIGGER keep_{table} BEFORE UPDATE OR DELETE OR TRUNCATE "
            f"ON {table} FOR EACH STATEMENT EXECUTE FUNCTION refuse_history_change()"
        ))


def hold(db: Session, model: type[Base], codes: Iterable[str]) -> None:
    """Keep these records to ourselves until commit, so two officers cannot change one at once.

    An update that changes nothing locks the row on PostgreSQL and SQLite alike. Everyone takes
    alerts before incidents, in code order, so two requests never wait for each other.
    """
    for code in sorted(set(codes)):
        db.execute(
            update(model).where(model.code == code).values(updated_at=model.updated_at),
            execution_options={"synchronize_session": False},
        )


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
