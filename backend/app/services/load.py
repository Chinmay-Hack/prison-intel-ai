"""How busy this computer is. Every figure is measured, and missing when it cannot be."""

import ctypes
import subprocess
import sys
import threading
import time
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import utcnow
from app.models import AudioSegment, ConversationAnalysis

FRESH_SECONDS = 4.0  # the card is asked at most this often, however many people look
RECENT = timedelta(minutes=10)
UNKNOWN = {"gpu_name": None, "gpu_memory_used_mb": None, "gpu_memory_total_mb": None,
           "gpu_percent": None}

_lock = threading.Lock()
_card: tuple[float, dict] = (0.0, UNKNOWN)


def graphics_card() -> dict:
    global _card
    with _lock:
        if time.monotonic() - _card[0] > FRESH_SECONDS or not _card[0]:
            _card = (time.monotonic(), _ask_card())
        return _card[1]


def _ask_card() -> dict:
    try:
        reply = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.used,memory.total,utilization.gpu",
             "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5, check=True,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        ).stdout.splitlines()[0]
        name, used, total, busy = (part.strip() for part in reply.split(","))
        return {"gpu_name": name, "gpu_memory_used_mb": int(used),
                "gpu_memory_total_mb": int(total), "gpu_percent": int(busy)}
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return UNKNOWN


class _MemoryStatus(ctypes.Structure):
    _fields_ = [("length", ctypes.c_ulong), ("percent", ctypes.c_ulong)] + [
        (name, ctypes.c_ulonglong) for name in (
            "total", "free", "page_total", "page_free", "virtual_total", "virtual_free", "extended")]


def memory() -> dict:
    total = used = None
    if sys.platform == "win32":
        status = _MemoryStatus()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            total, used = status.total, status.total - status.free
    return {"memory_used_gb": round(used / 1024**3, 1) if used else None,
            "memory_total_gb": round(total / 1024**3, 1) if total else None}


def averages(db: Session) -> dict:
    since = utcnow() - RECENT
    delay = db.scalar(select(func.avg(AudioSegment.delay_seconds))
                      .where(AudioSegment.created_at >= since))
    reading = db.scalar(select(func.avg(ConversationAnalysis.seconds)).where(
        ConversationAnalysis.created_at >= since, ConversationAnalysis.seconds > 0))
    return {
        "speech_delay_average": round(float(delay), 1) if delay is not None else None,
        "analysis_seconds_average": round(float(reading), 1) if reading is not None else None,
    }
