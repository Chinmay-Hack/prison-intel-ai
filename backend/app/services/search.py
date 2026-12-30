"""Search in conversation text. It is encrypted in the database, so it is read and compared here."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Alert, TranscriptSegment


def _holding(db: Session, key, first, second, term: str) -> set[int]:
    wanted = term.casefold()
    return {
        number for number, text, english in db.execute(select(key, first, second))
        if wanted in (text or "").casefold() or wanted in (english or "").casefold()
    }


def recordings_saying(db: Session, term: str) -> set[int]:
    return _holding(db, TranscriptSegment.recording_id, TranscriptSegment.text,
                    TranscriptSegment.translation, term)


def alerts_quoting(db: Session, term: str) -> set[int]:
    return _holding(db, Alert.id, Alert.evidence, Alert.evidence_translation, term)
