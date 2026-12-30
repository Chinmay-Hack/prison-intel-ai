"""Encryption of stored audio and conversation text (AES-256-GCM).

The key is DATA_ENCRYPTION_KEY in backend/.env. It protects copies of the database, the audio
folder and new backups. It does not protect a running computer that somebody else controls,
because the key is on it. Without the key the data cannot be read again by anyone.
"""

import base64
import binascii
import io
import json
import os
import struct
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator

from app.core.config import get_settings

TEXT_MARK = "enc1:"
FILE_MARK = b"PIAENC1\n"
NONCE, TAG = 12, 16
PIECE = 64 * 1024  # audio is sealed in pieces, so a player can jump without reading everything
HEADER = len(FILE_MARK) + 8 + 8  # mark, file nonce, plain size


class KeyProblem(Exception):
    """The key is missing or is not the one the data was stored with."""


@lru_cache(maxsize=4)
def _cipher(key: str) -> AESGCM:
    try:
        raw = base64.b64decode(key, validate=True)
    except (binascii.Error, ValueError):
        raw = b""
    if len(raw) != 32:
        raise KeyProblem(
            "DATA_ENCRYPTION_KEY is missing or not valid. Run: python -m app.setup_env"
        )
    return AESGCM(raw)


def cipher() -> AESGCM:
    return _cipher(get_settings().data_encryption_key)


def new_key() -> str:
    return base64.b64encode(AESGCM.generate_key(256)).decode()


def seal(text: str) -> str:
    nonce = os.urandom(NONCE)
    return TEXT_MARK + base64.b64encode(nonce + cipher().encrypt(nonce, text.encode(), None)).decode()


def unseal(stored: str) -> str:
    """Rows written before encryption existed have no mark and are returned as they are."""
    if not stored.startswith(TEXT_MARK):
        return stored
    raw = base64.b64decode(stored[len(TEXT_MARK):])
    try:
        return cipher().decrypt(raw[:NONCE], raw[NONCE:], None).decode()
    except InvalidTag as error:
        raise KeyProblem("Stored text cannot be read with this DATA_ENCRYPTION_KEY.") from error


class SealedText(TypeDecorator):
    """Text that is encrypted in the database. It cannot be searched or sorted with SQL."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else seal(value)

    def process_result_value(self, value, dialect):
        return None if value is None else unseal(value)


class SealedJSON(TypeDecorator):
    """JSON kept as encrypted text. Also reads what older versions stored as plain JSON."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else seal(json.dumps(value, ensure_ascii=False))

    def process_result_value(self, value, dialect):
        return None if value is None else json.loads(unseal(value))


# --- Audio files ------------------------------------------------------------------------

def _nonce(file_nonce: bytes, number: int) -> bytes:
    return file_nonce + struct.pack(">I", number)


def write_file(path: Path, data: bytes) -> None:
    """Written under another name first, so a crash never leaves half a file behind."""
    file_nonce, partial = os.urandom(8), path.with_name(path.name + ".part")
    head = FILE_MARK + file_nonce + struct.pack(">Q", len(data))
    try:
        with partial.open("wb") as target:
            target.write(head)
            for number, start in enumerate(range(0, len(data), PIECE)):
                target.write(cipher().encrypt(
                    _nonce(file_nonce, number), data[start:start + PIECE], head
                ))
        partial.replace(path)
    finally:
        partial.unlink(missing_ok=True)


def is_sealed_file(path: Path) -> bool:
    with path.open("rb") as file:
        return file.read(len(FILE_MARK)) == FILE_MARK


def file_size(path: Path) -> int:
    """Size of the audio itself, whether or not the file is encrypted."""
    with path.open("rb") as file:
        head = file.read(HEADER)
    return struct.unpack(">Q", head[-8:])[0] if head.startswith(FILE_MARK) else path.stat().st_size


def read_range(path: Path, start: int, end: int) -> Iterator[bytes]:
    """The audio from byte `start` up to, not including, byte `end`."""
    with path.open("rb") as file:
        head = file.read(HEADER)
        if not head.startswith(FILE_MARK):
            file.seek(start)
            while start < end and (data := file.read(min(PIECE, end - start))):
                start += len(data)
                yield data
            return
        file_nonce = head[len(FILE_MARK):len(FILE_MARK) + 8]
        for number in range(start // PIECE, (end - 1) // PIECE + 1 if end > start else 0):
            file.seek(HEADER + number * (PIECE + TAG))
            try:
                plain = cipher().decrypt(_nonce(file_nonce, number), file.read(PIECE + TAG), head)
            except InvalidTag as error:
                raise KeyProblem("The audio file is damaged or was stored with another key.") from error
            at = number * PIECE
            yield plain[max(0, start - at):end - at]


def read_file(path: Path) -> bytes:
    return b"".join(read_range(path, 0, file_size(path)))


def open_file(path: Path) -> io.BytesIO:
    return io.BytesIO(read_file(path))
