"""The permanent number of each telephone, for the administration of telephones.

It is not used to join a call any more: that needs a QR code (two_phone.py). It is stored encrypted,
together with a keyed digest that keeps it unique.
"""

import hashlib
import hmac
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Telephone

DIGITS = 6


def new_number() -> str:
    """Never starts with 0, so that nobody leaves it out."""
    return str(10 ** (DIGITS - 1) + secrets.randbelow(9 * 10 ** (DIGITS - 1)))


def digest(number: str) -> str:
    key = get_settings().data_encryption_key.encode()
    return hmac.new(key, b"access number " + number.encode(), hashlib.sha256).hexdigest()


def give(db: Session, phone: Telephone) -> None:
    """A number that no telephone has. The one it had before stops working with the commit."""
    while True:
        number = new_number()
        found = digest(number)
        if db.scalar(select(Telephone.id).where(Telephone.access_digest == found)) is None:
            break
    phone.access_number, phone.access_digest = number, found
    db.flush()


def find(db: Session, number: str) -> Telephone | None:
    return db.scalar(select(Telephone).where(Telephone.access_digest == digest(number)))
