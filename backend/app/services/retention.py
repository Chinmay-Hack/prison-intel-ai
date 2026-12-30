"""Delete old conversations automatically, once an administrator has switched this on.

What goes: the audio file, the transcript, the analyses and the quoted text in alerts. What
stays: that the call took place, the decisions officers made, and the audit trail. Conversations
that still matter are never touched: open alerts, open incidents, and work in progress.
"""

import logging
import threading
from datetime import datetime, timedelta

from sqlalchemy import Select, delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import SessionLocal, utcnow
from app.models import (
    AudioSegment, SpeakerChannel,
    Alert, AlertStatus, AppSetting, ConversationAnalysis, Incident, IncidentStatus, Recording,
    RecordingStatus, TranscriptSegment, User,
)
from app.services import audit

logger = logging.getLogger("uvicorn.error")

KEY = "retention"
DEFAULT = {"enabled": False, "days": 365}
CHECK_EVERY_SECONDS = 3600
BATCH = 200
GONE = "Deleted under the retention policy."


def current(db: Session) -> dict:
    stored = db.get(AppSetting, KEY)
    return {**DEFAULT, **(stored.value if stored else {})}


def change(db: Session, request, user: User, enabled: bool, days: int) -> None:
    before, stored = current(db), db.get(AppSetting, KEY)
    if stored is None:
        stored = AppSetting(key=KEY)
        db.add(stored)
    stored.value = {"enabled": enabled, "days": days}
    stored.updated_by_id, stored.updated_at = user.id, utcnow()
    audit.record(db, request, "settings.retention_changed", user_id=user.id,
                 entity_type="setting", entity_id=KEY, detail={"from": before, "to": stored.value})


def _due(days: int, now: datetime) -> Select:
    needed = Recording.alerts.any(
        (Alert.status != AlertStatus.RESOLVED)
        | Alert.incident.has(Incident.status != IncidentStatus.RESOLVED)
    )
    return select(Recording).where(
        Recording.recorded_at < now - timedelta(days=days),
        Recording.content_deleted_at.is_(None), ~needed,
        Recording.status.in_((RecordingStatus.COMPLETED, RecordingStatus.FAILED)),
    )


def count_due(db: Session, days: int) -> int:
    return db.scalar(select(func.count()).select_from(_due(days, utcnow()).subquery())) or 0


def run(db: Session, request=None, user: User | None = None) -> int:
    """Delete what is due. Does nothing while the policy is switched off."""
    policy, deleted = current(db), 0
    if not policy["enabled"]:
        return 0
    while batch := db.scalars(_due(policy["days"], utcnow()).limit(BATCH)).all():
        files = [recording.storage_name for recording in batch if recording.storage_name]
        for recording in batch:
            _empty(db, recording)
            audit.record(db, request, "recording.content_deleted",
                         user_id=user.id if user else None, entity_type="recording",
                         entity_id=recording.code, detail={"policy_days": policy["days"]})
        db.commit()
        # After the commit: a file without a record is found again, a record without a file is not.
        for name in files:
            (get_settings().audio_dir / name).unlink(missing_ok=True)
        deleted += len(batch)
    return deleted


def _empty(db: Session, recording: Recording) -> None:
    for table in (TranscriptSegment, ConversationAnalysis, SpeakerChannel, AudioSegment):
        db.execute(delete(table).where(table.recording_id == recording.id))
    for alert in recording.alerts:
        alert.evidence, alert.evidence_translation = GONE, None
        alert.reasoning, alert.uncertainties = GONE, []
    recording.summary = recording.waveform = recording.storage_name = None
    recording.notice, recording.content_deleted_at = GONE, utcnow()


def start() -> None:
    if get_settings().run_worker:
        threading.Thread(target=_keep_running, name="retention", daemon=True).start()


def _keep_running() -> None:
    wait = threading.Event()
    while True:
        try:
            with SessionLocal() as db:
                if deleted := run(db):
                    logger.info("Retention policy: content of %d recordings deleted", deleted)
        except Exception:
            logger.exception("The retention policy could not be applied")
        wait.wait(CHECK_EVERY_SECONDS)
