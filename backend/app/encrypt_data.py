"""Encrypt what was stored before encryption existed.

Usage: python -m app.encrypt_data

Safe to run again: what is encrypted already is skipped. Every audio file is read back and
compared before it replaces the original. Older backups are not touched and stay readable.
"""

import hashlib
import sys

from sqlalchemy import String, func, select, text, update
from sqlalchemy import cast as sql_cast

from app.core import crypto
from app.core.config import get_settings
from app.db import SessionLocal, create_schema, engine
from app.models import Alert, ConversationAnalysis, Recording, TranscriptSegment

TABLES = (Recording, TranscriptSegment, ConversationAnalysis, Alert)
SEALED = (crypto.SealedText, crypto.SealedJSON)


def encrypt_rows() -> dict[str, int]:
    done = {}
    with SessionLocal() as db:
        for model in TABLES:
            table = model.__table__
            columns = [c for c in table.columns if isinstance(c.type, SEALED)]
            count = 0
            for column in columns:
                plain = select(table.c.id, column).where(
                    column.is_not(None),
                    ~func.substr(sql_cast(column, String), 1, 5).in_([crypto.TEXT_MARK]),
                )
                for number, value in db.execute(plain).all():
                    db.execute(update(table).where(table.c.id == number).values({column: value}))
                    count += 1
            done[table.name] = count
        db.commit()
    return done


def encrypt_files() -> int:
    folder, done = get_settings().audio_dir, 0
    with SessionLocal() as db:
        known = db.execute(
            select(Recording.storage_name, Recording.sha256)
            .where(Recording.storage_name.is_not(None))
        ).all()
    for name, digest in known:
        path = folder / name
        if not path.is_file() or crypto.is_sealed_file(path):
            continue
        data = path.read_bytes()
        if digest and hashlib.sha256(data).hexdigest() != digest:
            print(f"{name}: does not match its stored checksum, left as it is")
            continue
        check = path.with_name(path.name + ".check")
        crypto.write_file(check, data)
        if crypto.read_file(check) != data:
            check.unlink()
            sys.exit(f"{name}: could not be read back. Nothing was changed for this file.")
        check.replace(path)
        done += 1
    return done


def main() -> None:
    crypto.cipher()
    create_schema()
    for table, count in encrypt_rows().items():
        print(f"{table}: {count} values encrypted")
    print(f"audio files: {encrypt_files()} encrypted")
    if engine.dialect.name == "postgresql":
        # PostgreSQL keeps old versions of rows until the tables are rewritten.
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            for model in TABLES:
                connection.execute(text(f"VACUUM FULL {model.__tablename__}"))


if __name__ == "__main__":
    main()
