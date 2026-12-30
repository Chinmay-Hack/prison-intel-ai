"""Live component checks. Each one probes the real dependency and says so when it is missing."""

import shutil
import tempfile
import time

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.config import get_settings
from app.db import SessionLocal, utcnow
from app.models import TranscriptSegment
from app.schemas import HealthComponent, SystemHealth
from app.services import analysis, phone_door, speech

LOW_DISK_GB = 5


def _database(db: Session) -> HealthComponent:
    engine_name = {"postgresql": "PostgreSQL", "sqlite": "SQLite"}.get(
        db.get_bind().dialect.name, db.get_bind().dialect.name
    )
    started = time.perf_counter()
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return HealthComponent(
            key="database", label="Database", status="down",
            detail=f"{engine_name} is not answering",
        )
    return HealthComponent(
        key="database", label="Database", status="operational",
        detail=f"{engine_name} connected",
        latency_ms=round((time.perf_counter() - started) * 1000, 1),
    )


def _storage() -> HealthComponent:
    directory = get_settings().audio_dir
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=directory) as probe:
            probe.write(b"ok")
        free_gb = shutil.disk_usage(directory).free / 1024**3
    except OSError:
        return HealthComponent(
            key="storage", label="Audio storage", status="down", detail="Folder is not writable"
        )
    return HealthComponent(
        key="storage", label="Audio storage",
        status="operational" if free_gb >= LOW_DISK_GB else "degraded",
        detail=f"Writable, {free_gb:.0f} GB free",
    )


def _encryption() -> HealthComponent:
    """Proves the key by reading something that is really stored."""
    status, detail = "operational", "Audio and transcripts are encrypted when stored"
    try:
        with SessionLocal() as db:
            db.scalar(select(TranscriptSegment.text).order_by(TranscriptSegment.id.desc()).limit(1))
        crypto.unseal(crypto.seal("ok"))
    except crypto.KeyProblem as error:
        status, detail = "down", str(error).rstrip(".")
    except SQLAlchemyError:
        status, detail = "degraded", "Could not be checked without the database"
    return HealthComponent(key="encryption", label="Encryption", status=status, detail=detail)


def _speech() -> HealthComponent:
    model = get_settings().whisper_model
    if not speech.is_installed():
        status, detail = "not_configured", "Faster-Whisper is not installed"
    elif not speech.is_downloaded():
        status, detail = "not_configured", f"Whisper {model} is not downloaded"
    elif device := speech.loaded_device():
        status, detail = "operational", f"Whisper {model} on the {device}"
    else:
        status, detail = "operational", f"Whisper {model} starts with the next recording"
    return HealthComponent(key="speech", label="Speech recognition", status=status, detail=detail)


def _analysis() -> HealthComponent:
    link = analysis.connection()
    where = "on this computer" if analysis.provider() == "ollama" else "in the cloud"
    # "Working" is only said after the model has really answered.
    status, detail = {
        "not_configured": ("not_configured", "AI is switched off. Development rules are in use"),
        "unchecked": ("degraded", f"{analysis.model_name()} is starting and has not answered yet"),
        "working": ("operational", f"{analysis.model_name()} is answering {where}"),
        "failing": ("down", f"{link.detail.rstrip('.')}. Only emergency phrases are checked"),
    }[link.state]
    return HealthComponent(
        key="analysis", label="Contextual analysis", status=status, detail=detail
    )


def _phones() -> HealthComponent:
    if phone_door.is_open():
        status, detail = "operational", "Phones on the same network can join calls"
    else:
        status, detail = "not_configured", phone_door.problem().rstrip(".").capitalize()
    return HealthComponent(key="phones", label="Joining by phone", status=status, detail=detail)


def check_system(db: Session) -> SystemHealth:
    components = [
        HealthComponent(
            key="api", label="Application API", status="operational", detail="Answering requests"
        ),
        _database(db), _storage(), _encryption(), _speech(), _analysis(), _phones(),
    ]
    states = {
        # Without the AI model everything else still works, so that alone is not an outage.
        "degraded" if component.key == "analysis" and component.status == "down"
        else component.status for component in components
    }
    overall = (
        "down" if "down" in states
        else "degraded" if states & {"degraded", "not_configured"}
        else "operational"
    )
    return SystemHealth(status=overall, checked_at=utcnow(), components=components)
