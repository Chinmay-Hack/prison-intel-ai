"""Turn a stored recording into a transcript, an analysis and, when justified, alerts.

One background thread does this work, because the speech model uses the whole GPU.
"""

import logging
import queue
import threading
import time
from dataclasses import replace

import numpy as np
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import SessionLocal, utcnow
from app.models import (
    Alert, ConversationAnalysis, Recording, RecordingStatus, TranscriptSegment,
)
from app.services import analysis, audio_files, calls, concerns, speakers, speech
from app.services.audio_files import AudioRejected
from app.services.speech import SpeechUnavailable

logger = logging.getLogger("uvicorn.error")

_jobs: queue.Queue[int] = queue.Queue()
_worker: threading.Thread | None = None

STOPPED = "The server stopped while this file was being processed. Try again."


def submit(recording_id: int) -> None:
    _jobs.put(recording_id)


def waiting() -> int:
    return _jobs.qsize()


def start() -> None:
    """Start the worker and pick up what the previous run of the server left behind."""
    global _worker
    if not get_settings().run_worker or (_worker and _worker.is_alive()):
        return
    with SessionLocal() as db:
        # Not restarted automatically: a file that crashes the server would do it forever.
        db.execute(
            update(Recording).where(Recording.status == RecordingStatus.PROCESSING)
            .values(status=RecordingStatus.FAILED, stage=None, progress=None, error_message=STOPPED)
        )
        db.commit()
        waiting = db.scalars(
            select(Recording.id).where(Recording.status == RecordingStatus.QUEUED)
            .order_by(Recording.id)
        ).all()
    for recording_id in waiting:
        submit(recording_id)
    _worker = threading.Thread(target=_run, name="recordings", daemon=True)
    _worker.start()


def _run() -> None:
    speech.warm_up()
    while True:
        recording_id = _jobs.get()
        try:
            process(recording_id)
        except Exception:
            logger.exception("Recording %s could not be processed", recording_id)


def process(recording_id: int) -> None:
    with SessionLocal() as db:
        recording = db.get(Recording, recording_id)
        if recording is None or recording.status != RecordingStatus.QUEUED:
            return
        started = time.perf_counter()
        recording.status = RecordingStatus.PROCESSING
        recording.error_message = None
        db.commit()
        try:
            transcribed = bool(recording.segments) or recording.speech_model is not None
            if not transcribed:
                _transcribe(db, recording)
            _analyze(db, recording)
        except (AudioRejected, SpeechUnavailable) as error:
            _fail(db, recording, str(error))
            return
        except Exception:
            logger.exception("Processing %s failed", recording.code)
            _fail(db, recording, "Processing stopped because of an unexpected error. Try again.")
            return
        if not transcribed:
            recording.processing_seconds = round(time.perf_counter() - started, 1)
        recording.status = RecordingStatus.COMPLETED
        recording.stage = recording.progress = None
        recording.processed_at = utcnow()
        db.commit()


def _fail(db: Session, recording: Recording, message: str) -> None:
    db.rollback()
    recording.status = RecordingStatus.FAILED
    recording.stage = recording.progress = None
    recording.error_message = message
    db.commit()


def _transcribe(db: Session, recording: Recording) -> None:
    recording.stage, recording.progress = "transcribing", 0.0
    db.commit()
    last_saved = time.monotonic()

    def on_progress(share: float) -> None:
        nonlocal last_saved
        if time.monotonic() - last_saved >= 1:
            recording.progress = round(share, 3)
            db.commit()
            last_saved = time.monotonic()

    sounds, layout, warning = audio_files.decode_channels(
        recording.storage_name, recording.channel_layout)
    channels = calls.channels(sounds, layout)
    notices, found, heard = [warning], [], {}
    for channel, samples in zip(channels, sounds, strict=True):
        if len(sounds) > 1 and not speech.has_speech(samples):
            continue
        done = channel.position / len(sounds)
        transcript = speech.transcribe(
            samples, recording.language,
            lambda share, done=done: on_progress(done + share / len(sounds)))
        recording.speech_model = transcript.model
        if len(sounds) == 1 or transcript.lines:
            notices.append(transcript.notice)
        lines = [replace(line, language=line.language or transcript.language)
                 for line in transcript.lines]
        for line in lines:
            heard[line.language] = heard.get(line.language, 0) + line.end - line.start
        if channel.attribution == calls.BY_VOICE:
            found += _with_voices(recording, channel, samples, lines)
        else:
            found += [(line, channel.side, channel.position) for line in lines]

    recording.duration_seconds = round(sounds[0].size / audio_files.SAMPLE_RATE, 2)
    recording.waveform = audio_files.waveform(
        np.maximum.reduce([np.abs(sound) for sound in sounds]))
    recording.channel_layout, recording.channels = layout, channels
    recording.language = max(heard, key=heard.get) if heard else None
    recording.notice = " ".join(dict.fromkeys(filter(None, notices))) or (
        None if found else speech.NO_SPEECH)
    for position, item in enumerate(sorted(found, key=lambda item: item[0].start)):
        recording.segments.append(calls.segment(recording.id, position, *item))
    db.commit()


def _with_voices(recording: Recording, channel, samples: np.ndarray, lines: list) -> list[tuple]:
    """Follow the voices through the recording, one stretch of audio after the other."""
    separator, found, waiting = speakers.Separator(), [], list(lines)
    try:
        end = 0.0
        while waiting:
            # Half a window of new audio each time, so voices are compared across the cuts.
            end = max(end + speakers.WINDOW_SECONDS / 2, waiting[0].end)
            turns = separator.turns(samples, end)
            ready = [line for line in waiting if line.end <= end]
            waiting = waiting[len(ready):]
            found += [(part, side, channel.position)
                      for line in ready for part, side in calls.by_voice(line, turns)]
        return found
    except Exception:
        logger.exception("The voices of %s could not be told apart", recording.code)
        channel.attribution, channel.note = calls.NOT_KNOWN, calls.SEPARATION_FAILED
        return [(line, channel.side, channel.position) for line in lines]


def _analyze(db: Session, recording: Recording) -> None:
    recording.stage, recording.progress = "analyzing", None
    db.commit()
    lines = [to_line(segment) for segment in recording.segments]
    known = concerns.known_alerts(db, recording.id)

    def raise_all(findings: list[analysis.Finding], origin: concerns.Origin) -> list[Alert]:
        categories = {finding.category for finding in findings}
        return [concerns.record(db, recording, finding, origin, known, categories)
                for finding in findings]

    # First, and stored at once, because it must not depend on what the model does.
    if analysis.provider() != "rules":
        raise_all(analysis.emergencies(lines), concerns.Origin(analysis.SAFEGUARD_ENGINE, "whole"))
        db.commit()

    outcome = analysis.analyze(lines, recording.language)
    alerts = raise_all(
        outcome.result.findings,
        concerns.Origin(outcome.engine, "whole", outcome.prompt_version),
    )
    if outcome.status == "completed" and outcome.engine not in {"none", analysis.RULES_ENGINE}:
        concerns.note_unshared(db, known, alerts)
    concerns.remember(
        db, save_analysis(db, recording, outcome, alerts), known, outcome, alerts)


def to_line(segment: TranscriptSegment) -> analysis.Line:
    return analysis.Line(
        segment.position, segment.start_seconds, segment.end_seconds, segment.text,
        segment.translation, segment.speaker,
    )


def save_analysis(
    db: Session, recording: Recording, outcome: analysis.Analysis, alerts: list[Alert],
    heard_seconds: float | None = None,
) -> ConversationAnalysis:
    """Keep the whole reading, including what was weighed and what stayed unclear."""
    result = outcome.result
    if outcome.status == "completed":
        recording.summary = result.summary.strip() or None
    run = ConversationAnalysis(
        recording_id=recording.id, engine=outcome.engine, status=outcome.status,
        prompt_version=outcome.prompt_version, details=outcome.details or None,
        summary=result.summary.strip() or None,
        findings=[
            {**finding.model_dump(mode="json", exclude={"continues"}), "alert_code": alert.code}
            for finding, alert in zip(result.findings, alerts, strict=True)
        ],
        considered=[item.model_dump(mode="json") for item in result.considered],
        unclear=[item.model_dump(mode="json") for item in result.unclear],
        note=outcome.note, seconds=round(outcome.seconds, 2), heard_seconds=heard_seconds,
    )
    db.add(run)
    db.flush()
    return run
