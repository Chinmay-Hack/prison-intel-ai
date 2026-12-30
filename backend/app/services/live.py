"""Following a conversation while it goes on, one per telephone station.

This file plays prerecorded conversations, for demonstrations and tests. Calls between two real
phones are in two_phone.py and use the same Monitor.

A stored recording is treated as a call that is happening now. Its audio "arrives" at normal
speed, is transcribed in short chunks, and is read again whenever there is more to understand.
No microphone, phone line or other outside source is involved, and none can be connected here.

Every call has its own audio, transcript, memory and alerts; they share only the graphics card,
where services/gpu.py decides whose turn it is.

Two threads work on each session. One listens (audio to transcript lines) and one thinks (lines
to analysis and alerts), so a slow answer from the model never holds up the transcript.

A call has two ends. When the source keeps them on separate channels, each channel is heard on its
own and the channel says which end a line came from. When both people are on one channel, their
voices are only told apart as speaker 1 and speaker 2 (services/speakers.py). Either way there is
one transcript in the order things were said, which is what the analysis reads.

How chunks overlap: speech that reaches the edge of the audio heard so far may be cut off. It is
kept back as a draft, and the next chunk starts again in the silence before it. So the same audio
can be heard twice, but every line is stored once, complete and in order.
"""

import io
import logging
import threading
import time
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.config import get_settings
from app.db import SessionLocal, utcnow
from app.models import (
    Alert, AudioSegment, AudioSource, ChannelLayout, LiveFeedSession, Recording, RecordingSource,
    RecordingStatus, SessionStatus, Side, Telephone, User,
)
from app.scenarios import Scenario
from app.services import (
    analysis, audio_files, audit, calls, concerns, gpu, pipeline, speakers, speech,
)
from app.services.audio_files import SAMPLE_RATE, AudioRejected
from app.services.reviews import Refused, is_senior
from app.services.speech import SpeechUnavailable

logger = logging.getLogger("uvicorn.error")

CHUNK_SECONDS = 4.0  # new audio per step
EDGE_SECONDS = 1.0  # speech ending closer than this to the edge may still go on
PAUSE_SECONDS = 0.3  # a silence between lines that is safe to cut in
MAX_WINDOW_SECONDS = 28.0  # the speech model works on at most 30 seconds at once
MIN_WINDOW_SECONDS = 0.3
POLL_SECONDS = 0.1
SPEED = 1.0  # seconds of audio per second. Only tests change this.

SERVER_STOPPED = "The server stopped while this session was running. Start it again."
NOT_READ = "The AI analysis did not finish, so an officer still has to read this conversation."


class Clock:
    """How much of the audio has arrived. It stands still while the session is paused."""

    def __init__(self, duration: float):
        self.duration = duration
        self._before = 0.0
        self._since: float | None = time.monotonic()
        self._lock = threading.Lock()

    @property
    def running(self) -> bool:
        return self._since is not None

    def read(self) -> float:
        with self._lock:
            passed = 0.0 if self._since is None else (time.monotonic() - self._since) * SPEED
            return min(self.duration, self._before + passed)

    def stop(self) -> None:
        heard = self.read()
        with self._lock:
            self._before, self._since = heard, None

    def start(self) -> None:
        with self._lock:
            if self._since is None:
                self._since = time.monotonic()


@dataclass
class Channel:
    """One channel of the call, with everything that belongs to it alone."""

    position: int
    side: Side  # UNKNOWN when both people are on this channel
    samples: np.ndarray
    separator: speakers.Separator | None = None
    unfinished: str = ""  # the line that may still go on
    # Complete lines that wait for the other channel, so the transcript stays in spoken order.
    held: list[speech.SpokenLine] = field(default_factory=list)
    complete_to: float = 0.0  # audio before this has its final transcript
    looked_to: float = 0.0

    @property
    def draft(self) -> str | None:
        """What was heard and is not stored yet, so a stored line is never shown twice."""
        return " ".join(filter(None, (*(line.text for line in self.held), self.unfinished))) or None


@dataclass(frozen=True)
class Spoken:
    """A finished line and who said it, as far as that is known."""

    line: speech.SpokenLine
    side: Side
    channel: int


class Monitor:
    """One running session. The database holds everything that must survive it."""

    simulated = True

    def __init__(self, session: LiveFeedSession, recording: Recording, channels: list[Channel]):
        self.code = session.code
        self.session_id = session.id
        self.recording_id = recording.id
        self.fixed_language = recording.language  # chosen by the officer, or None to detect it
        self.language = recording.language
        self.telephone_id = session.telephone_id
        self.channels = channels
        self.clock = Clock(channels[0].samples.size / SAMPLE_RATE)
        self.lines: list[analysis.Line] = []  # complete lines only, all of them stored
        self.notice: str | None = recording.notice
        self.stopped = False  # an officer ended it early
        self.cut_off = False  # and that was in the middle of a sentence
        self.feed_lost_at: float | None = None  # seconds into the call, while the feed is gone
        self.interruptions: list[str] = []
        self.urgent = False  # an emergency phrase was heard, so this call goes first
        self.transcribing = self.analyzing = False
        self.version = 0  # changes whenever a viewer should be told something
        self.speech_delay: float | None = None  # seconds from hearing the last audio to its text
        self.analysis_seconds: float | None = None  # what the last reading took, waiting included
        self._spoken_time: dict[str, float] = {}
        self._storing = threading.Lock()  # listening and failing can both store lines
        self._work_seconds = 0.0
        self.end_reason = "finished"
        self._all_transcribed = False
        self._lines_read = 0
        self._memory = analysis.Memory()
        self._unread = False  # the last analysis failed
        self._raising = threading.Lock()  # both threads can raise alerts
        self._over = threading.Lock()  # held for good by whoever ends the session

    # --- what viewers see

    def touch(self) -> None:
        self.version += 1

    @property
    def samples(self) -> np.ndarray:
        return self.channels[0].samples

    @property
    def _looked_to(self) -> float:
        return min(channel.looked_to for channel in self.channels)

    @property
    def draft(self) -> str | None:
        return " ".join(c.draft for c in self.channels if c.draft) or None

    @property
    def closing(self) -> bool:
        """No more audio will arrive, but the last of it may still be worked on."""
        return self.stopped or self.clock.read() >= self.clock.duration

    @property
    def behind_seconds(self) -> float:
        """Audio that was heard and is not transcribed yet."""
        return round(max(0.0, self.clock.read() - self._looked_to), 1)

    @property
    def unread_lines(self) -> int:
        return len(self.lines) - self._lines_read

    def _caller(self) -> gpu.Caller:
        return gpu.Caller(self.code, gpu.EMERGENCY if self.urgent else gpu.LIVE, self.touch)

    # --- the audio feed

    def lose_feed(self) -> None:
        if self.feed_lost_at is None and not self.closing:
            self.feed_lost_at = self.clock.read()
            self._lost_since = time.monotonic()
            self.clock.stop()
            self.touch()

    def regain_feed(self, keep_paused: bool) -> None:
        if self.feed_lost_at is None:
            return
        self.interruptions.append(
            f"The audio feed was disconnected at {_clock_text(self.feed_lost_at)} for "
            f"{round(time.monotonic() - self._lost_since)} seconds."
        )
        self.feed_lost_at = None
        if not keep_paused:
            self.clock.start()
        self.touch()

    # --- listening

    def _nothing_more(self) -> bool:
        """All the audio there will ever be has arrived."""
        return self.closing

    def _arrived(self, channel: Channel, heard: float) -> float:
        """How much of this channel can be worked on."""
        return heard

    def _progress(self) -> float | None:
        return round(self._looked_to / self.clock.duration, 3)

    def _is_due(self) -> bool:
        waiting = self.clock.read() - self._looked_to
        # While paused, catch up with everything that was already heard.
        return (
            self.closing or waiting >= CHUNK_SECONDS
            or (not self.clock.running and waiting >= MIN_WINDOW_SECONDS)
        )

    def listen(self) -> bool:
        """Transcribe the next chunk. False once everything that will ever arrive is done."""
        closing = self._nothing_more()  # read before the clock, which stands still by then
        heard, now = self.clock.read(), time.monotonic()
        self.transcribing = True
        self.touch()
        done = [self._hear(channel, self._arrived(channel, heard), now, closing)
                for channel in self.channels]
        last = all(done)
        self._release(everything=last)
        self.transcribing = False
        self.touch()
        return not last

    def _hear(self, channel: Channel, heard: float, now: float, closing: bool) -> bool:
        """The next chunk of one channel. True when all of its audio is done."""
        start = channel.complete_to
        end = min(heard, start + MAX_WINDOW_SECONDS)
        last = closing and end >= heard
        spoken, model, began = [], None, time.perf_counter()
        clip = channel.samples[int(start * SAMPLE_RATE):int(end * SAMPLE_RATE)]
        # One person listens while the other talks, so half of a two-channel call is silence.
        if end - start >= MIN_WINDOW_SECONDS and (
                len(self.channels) == 1 or speech.has_speech(clip)):
            earlier = [line.text for line in self.lines if line.speaker == channel.side.value]
            if len(self.channels) == 1:
                earlier = [line.text for line in self.lines]
            with gpu.on_behalf_of(self._caller()):
                transcript = speech.transcribe_chunk(
                    clip, self.fixed_language, " ".join(earlier[-3:]), **self._language_hint())
            model = transcript.model
            spoken = [
                replace(
                    line, start=round(line.start + start, 2), end=round(line.end + start, 2),
                    language=line.language or transcript.language,
                    words=tuple((a + start, b + start, text) for a, b, text in line.words),
                )
                for line in transcript.lines
            ]
            if spoken and transcript.notice and not self.lines:
                self.notice = " ".join(filter(None, (self.notice, transcript.notice)))

        count = len(spoken) if last else _complete_lines(
            spoken, end, must_move_on=end - start >= MAX_WINDOW_SECONDS
        )
        if self.stopped and last and spoken and spoken[-1].end > end - EDGE_SECONDS:
            # Stopped in mid-sentence. The speech model invents an ending for half a sentence,
            # and invented words must never become a record.
            count, self.cut_off = count - 1, True
        ready, waiting = spoken[:count], spoken[count:]
        if last:
            channel.complete_to = end
        elif not waiting:
            # Nothing but silence before the edge, so only the last moment is heard again.
            channel.complete_to = max(start, ready[-1].end if ready else 0.0, end - EDGE_SECONDS)
        else:
            silence_from = ready[-1].end if ready else start
            channel.complete_to = (silence_from + max(silence_from, waiting[0].start)) / 2
        fresh_from, channel.looked_to = channel.looked_to, end
        channel.held += ready
        work = time.perf_counter() - began
        self._work_seconds += work
        self.speech_delay = round(max(0.0, heard - end) + time.monotonic() - now, 1)
        if end > fresh_from:
            self._note_audio(channel, fresh_from, end, len(ready), work, model)
        channel.unfinished = "" if last else " ".join(line.text for line in waiting)
        self.touch()
        return last

    def _note_audio(
        self, channel: Channel, start: float, end: float, lines: int, work: float,
        model: str | None,
    ) -> None:
        with SessionLocal() as db:
            db.add(AudioSegment(
                recording_id=self.recording_id, channel=channel.position,
                start_seconds=round(start, 2), end_seconds=round(end, 2), lines=lines,
                work_seconds=round(work, 2), delay_seconds=self.speech_delay,
            ))
            recording = db.get(Recording, self.recording_id)
            session = db.get(LiveFeedSession, self.session_id)
            recording.progress = self._progress()
            recording.speech_model = model or recording.speech_model
            session.chunks_processed += 1
            session.heard_seconds = round(self._looked_to, 2)
            db.commit()

    def _release(self, everything: bool) -> None:
        """Store finished lines, but only up to where every channel is finished."""
        with self._storing:
            until = min(channel.complete_to for channel in self.channels)
            ready: list[Spoken] = []
            waiting = [channel.held for channel in self.channels]
            for channel in self.channels:
                count = len(channel.held) if everything or len(self.channels) == 1 else sum(
                    line.start < until for line in channel.held)
                lines, channel.held = channel.held[:count], channel.held[count:]
                ready += self._attributed(channel, lines)
            if ready or everything:
                try:
                    self._store(sorted(ready, key=lambda item: item.line.start))
                except Exception:  # not stored, so still waiting: fail() tries once more
                    for channel, held in zip(self.channels, waiting, strict=True):
                        channel.held = held
                    raise

    def _attributed(self, channel: Channel, lines: list[speech.SpokenLine]) -> list[Spoken]:
        if channel.side != Side.UNKNOWN or not channel.separator or not lines:
            return [Spoken(line, channel.side, channel.position) for line in lines]
        try:
            turns = channel.separator.turns(channel.samples, channel.looked_to)
        except Exception:  # the words matter more than who said them
            logger.exception("The voices of %s could not be told apart", self.code)
            channel.separator, self.notice = None, " ".join(filter(None, (
                self.notice, calls.SEPARATION_FAILED)))
            return [Spoken(line, Side.UNKNOWN, channel.position) for line in lines]
        return [Spoken(part, side, channel.position)
                for line in lines for part, side in calls.by_voice(line, turns)]

    def _language_hint(self) -> dict:
        return {}

    def _store(self, spoken: list[Spoken]) -> None:
        first = len(self.lines)
        for item in spoken:
            code = item.line.language
            if code:
                self._spoken_time[code] = (
                    self._spoken_time.get(code, 0.0) + item.line.end - item.line.start)
        if not self.fixed_language and self._spoken_time:
            self.language = max(self._spoken_time, key=self._spoken_time.get)
        with SessionLocal() as db:
            recording = db.get(Recording, self.recording_id)
            db.add_all(
                calls.segment(self.recording_id, first + index, item.line, item.side, item.channel)
                for index, item in enumerate(spoken)
            )
            recording.language = self.language
            recording.notice = self.notice
            db.commit()
        self.lines = self.lines + [
            analysis.Line(
                first + index, item.line.start, item.line.end, item.line.text,
                item.line.translation, item.side.value,
            )
            for index, item in enumerate(spoken)
        ]
        if spoken and analysis.provider() != "rules":
            self._check_emergencies()

    def _check_emergencies(self) -> None:
        """At once and without the model, which may be busy, slow or not running at all."""
        findings = analysis.emergencies(self.lines)
        if findings:
            self.urgent = True
            with self._raising, SessionLocal() as db:
                self._raise(db, findings, concerns.Origin(analysis.SAFEGUARD_ENGINE, "so_far"))
                db.commit()

    # --- thinking

    def think(self, final: bool) -> None:
        """Read the conversation so far, from its beginning, and raise what needs a person."""
        with gpu.on_behalf_of(self._caller()):
            if analysis.provider() == "rules":
                self._think(final)
            else:
                # Wait first and look afterwards, so what is read includes everything said while
                # another call had its turn.
                with gpu.language.turn():
                    self._think(final)

    def _think(self, final: bool) -> None:
        lines, heard = self.lines, self._looked_to
        self.analyzing = True
        began = time.perf_counter()
        self.touch()
        with SessionLocal() as db:
            reported = [
                analysis.Reported(number, alert.category, alert.evidence_lines)
                for number, alert in enumerate(
                    concerns.known_alerts(db, self.recording_id), start=1)
            ]
        outcome = analysis.analyze(
            lines, self.language, reported=reported, ongoing=not final, memory=self._memory
        )
        self._unread = outcome.status == "failed"
        context = "so_far" if not final else "stopped_early" if self.stopped else "whole"
        with self._raising, SessionLocal() as db:
            recording = db.get(Recording, self.recording_id)
            alerts = self._raise(
                db, outcome.result.findings,
                concerns.Origin(outcome.engine, context, outcome.prompt_version),
            )
            if final and not self._unread and outcome.engine not in {"none", analysis.RULES_ENGINE}:
                concerns.note_unshared(
                    db, concerns.known_alerts(db, self.recording_id), alerts
                )
            run = pipeline.save_analysis(
                db, recording, outcome, alerts, heard_seconds=round(heard, 2))
            concerns.remember(
                db, run, concerns.known_alerts(db, self.recording_id), outcome, alerts)
            db.commit()
        self._lines_read = len(lines)
        self.analysis_seconds = round(time.perf_counter() - began, 1)
        self.analyzing = False
        self.touch()

    def _raise(
        self, db: Session, findings: list[analysis.Finding], origin: concerns.Origin
    ) -> list[Alert]:
        """One alert per concern, however often the conversation is read."""
        recording = db.get(Recording, self.recording_id)
        known = concerns.known_alerts(db, self.recording_id)
        categories = {finding.category for finding in findings}
        return [
            concerns.record(db, recording, finding, origin, known, categories, self.code)
            for finding in findings
        ]

    # --- the two threads

    def run(self) -> None:
        for work in (self._keep_listening, self._keep_thinking):
            threading.Thread(target=work, name=f"{self.code} {work.__name__}", daemon=True).start()

    def _keep_listening(self) -> None:
        try:
            while not self._over.locked():
                if not self._is_due():
                    time.sleep(POLL_SECONDS)
                elif not self.listen():
                    self._all_transcribed = True
                    return
        except (SpeechUnavailable, AudioRejected) as error:
            self.fail(str(error))
        except SQLAlchemyError:
            logger.exception("The database failed while listening to %s", self.code)
            self.fail("Transcription stopped because the database did not answer.")
        except Exception:
            logger.exception("Listening to %s failed", self.code)
            self.fail("Transcription stopped because of an unexpected error.")

    def _keep_thinking(self) -> None:
        try:
            while not self._over.locked():
                done = self._all_transcribed  # read before the lines, so none can be missed
                if done:
                    self.think(final=True)
                    self.finish()
                elif len(self.lines) > self._lines_read:
                    self.think(final=False)
                else:
                    time.sleep(POLL_SECONDS)
        except Exception:
            logger.exception("Analyzing %s failed", self.code)
            self.fail("The analysis stopped because of an unexpected error.")

    # --- the end

    def finish(self) -> None:
        if not self._over.acquire(blocking=False):
            return
        with SessionLocal() as db:
            recording = db.get(Recording, self.recording_id)
            session = db.get(LiveFeedSession, self.session_id)
            notes = [recording.notice] if recording.notice else []
            if self.feed_lost_at is not None:
                self.interruptions.append(
                    f"The audio feed was disconnected at {_clock_text(self.feed_lost_at)} "
                    "and did not come back."
                )
            notes += self.interruptions
            if self.stopped:
                notes.append(
                    f"Monitoring was stopped after {int(self._looked_to)} of "
                    f"{int(self.clock.duration)} seconds. The rest was not transcribed or analyzed."
                )
                if self.cut_off:
                    notes.append("The sentence being spoken at that moment was left out.")
            if not self.lines:
                notes.append("No speech was found.")
            if self._unread:
                notes.append(NOT_READ)
            recording.notice = " ".join(notes) or None
            recording.status = RecordingStatus.COMPLETED
            recording.stage = recording.progress = None
            recording.processing_seconds = round(self._work_seconds, 1)
            recording.processed_at = utcnow()
            session.status = SessionStatus.ENDED
            session.end_reason = "stopped" if self.stopped else self.end_reason
            self._keep_audio(db, recording)
            self._close(db, session, "live.ended", {"reason": session.end_reason})

    def fail(self, message: str) -> None:
        """Keep everything heard so far, and say plainly that the rest is missing."""
        if not self._over.acquire(blocking=False):
            return
        try:
            self._release(everything=True)  # lines that waited for the other channel
        except Exception:
            logger.exception("The last lines of %s could not be stored", self.code)
            message += " The last lines heard could not be stored."
        with SessionLocal() as db:
            recording = db.get(Recording, self.recording_id)
            session = db.get(LiveFeedSession, self.session_id)
            _mark_failed(session, recording, message)
            self._keep_audio(db, recording)
            self._close(db, session, "live.failed", {"reason": message}, success=False)

    def _keep_audio(self, db: Session, recording: Recording) -> None:
        """Prerecorded audio is stored before the session starts."""

    def _close(
        self, db: Session, session: LiveFeedSession, action: str, detail: dict, success=True
    ) -> None:
        self.clock.stop()
        session.ended_at, session.paused_at = utcnow(), None
        session.heard_seconds = round(self._looked_to, 2)
        audit.record(db, None, action, entity_type="live", entity_id=self.code,
                     detail=detail, success=success)
        db.commit()
        _monitors.pop(self.code, None)
        self.transcribing = self.analyzing = False
        self.touch()


def _clock_text(seconds: float) -> str:
    return f"{int(seconds) // 60:02d}:{int(seconds) % 60:02d}"


def _complete_lines(spoken: list[speech.SpokenLine], edge: float, must_move_on: bool) -> int:
    """How many of these lines cannot change any more, cutting only where nobody speaks."""
    if not spoken:
        return 0
    ends = [line.start for line in spoken[1:]] + [edge]
    pauses = [following - line.end for line, following in zip(spoken, ends, strict=True)]
    if pauses[-1] >= EDGE_SECONDS:
        return len(spoken)
    between = pauses[:-1]
    for index in range(len(between), 0, -1):
        if between[index - 1] >= PAUSE_SECONDS:
            return index
    if not must_move_on:
        return 0
    # Half a minute without a pause: cut at the longest one, or the session would never move on.
    return between.index(max(between)) + 1 if between else len(spoken)


# --- Sessions -------------------------------------------------------------------------

_monitors: dict[str, Monitor] = {}
_starting = threading.Lock()
# Calls that wait for their two phones, with the station they hold. See services/two_phone.py.
waiting: dict[str, int] = {}


@dataclass(frozen=True)
class Source:
    """Prerecorded audio that may be used, and who approved it."""

    path: Path
    title: str
    location: str
    language: str | None
    authorization_reference: str
    is_demo: bool
    origin: str
    filename: str | None = None
    layout: ChannelLayout | None = None
    # A second recording of the same call. `path` then holds the prison side, this the visitor's.
    visitor_path: Path | None = None


def scenario_path(scenario: Scenario) -> Path:
    return get_settings().demo_audio_dir / scenario.filename


def from_scenario(scenario: Scenario) -> Source:
    return Source(
        scenario_path(scenario), scenario.title, "Simulated call", scenario.fixed_language,
        "DEMO-AUTHORIZATION", True, f"scenario {scenario.key}", scenario.filename,
        scenario.layout,
    )


def from_recordings(prison: Recording, visitor: Recording) -> Source:
    """Two recordings of one call, one from each end."""
    if prison.id == visitor.id:
        raise Refused(422, "Choose two different recordings, one for each side.")
    first, second = from_recording(prison), from_recording(visitor)
    references = sorted({first.authorization_reference, second.authorization_reference})
    return replace(
        first, layout=ChannelLayout.PRISON_FIRST, visitor_path=second.path,
        authorization_reference=", ".join(references)[:120],
        is_demo=first.is_demo or second.is_demo, filename=None,
        language=first.language if first.language == second.language else None,
        origin=f"{prison.code} (prison side) and {visitor.code} (visitor side)",
    )


def from_recording(recording: Recording) -> Source:
    if recording.storage_name is None or not recording.authorization_reference:
        raise Refused(409, "This record has no authorized audio file, so it cannot be monitored.")
    return Source(
        get_settings().audio_dir / recording.storage_name, recording.title, recording.location,
        # A call in several languages must not be forced into the one that was used most.
        recording.language if len({s.language for s in recording.segments}) < 2 else None,
        recording.authorization_reference, recording.is_demo, recording.code,
        layout=recording.channel_layout,
    )


def find(code: str) -> Monitor | None:
    return _monitors.get(code)


def running() -> list[Monitor]:
    return list(_monitors.values())


def on_telephone(telephone_id: int) -> Monitor | None:
    """The call in progress at this station. There is never more than one."""
    return next((m for m in list(_monitors.values()) if m.telephone_id == telephone_id), None)


def call_on(telephone_id: int) -> str | None:
    """The call that occupies this station, also while it waits for its phones."""
    monitor = on_telephone(telephone_id)
    return monitor.code if monitor else next(
        (code for code, held in list(waiting.items()) if held == telephone_id), None)


def check_room(phone: Telephone) -> None:
    """Refuse a call this station or this computer cannot take now. Needs `_starting`."""
    _check_station(phone)
    settings = get_settings()
    if len(_monitors) + len(waiting) >= settings.max_live_sessions:
        raise Refused(409, f"{settings.max_live_sessions} calls are already in progress. "
                           "End one first.")
    slowest = max((m.behind_seconds for m in running()), default=0.0)
    if slowest > settings.max_live_delay_seconds:
        raise Refused(409, f"A running call is already {slowest:.0f} seconds behind. Wait until "
                           "the computer has caught up, or stop a call.")


def _check_station(phone: Telephone) -> None:
    if not phone.is_active:
        raise Refused(409, f"{phone.code} is inactive. Activate it first.")
    if not phone.monitoring_authorized:
        raise Refused(409, f"Monitoring is not authorized for {phone.code}.")
    if phone.audio_source not in (None, AudioSource.SIMULATED):
        raise Refused(409, f"{phone.code} is set to a real telephone source. No such connection "
                           "exists in this prototype. Set it to the simulated feed first.")
    if not phone.feed_connected:
        raise Refused(409, f"The audio feed of {phone.code} is disconnected. Connect it first.")
    if call_on(phone.id):
        raise Refused(409, f"{phone.code} already has a call in progress.")


def start(
    db: Session, request, user: User, source: Source, phone: Telephone
) -> LiveFeedSession:
    """Begin a session on a private copy of the audio, so every run is a record of its own."""
    with _starting:
        check_room(phone)
        if not all(path.is_file() for path in (source.path, source.visitor_path) if path):
            raise Refused(409, "The audio file is missing from storage.")
        try:
            stored = audio_files.store_upload(_joined(source) or crypto.open_file(source.path))
        except AudioRejected as error:
            raise Refused(422, str(error)) from error
        try:
            return _begin(db, request, user, source, stored, phone)
        except AudioRejected as error:
            _discard(stored)
            raise Refused(422, str(error)) from error
        except Exception:
            _discard(stored)
            raise


def _joined(source: Source) -> io.BytesIO | None:
    if source.visitor_path is None:
        return None
    return io.BytesIO(audio_files.join_sides(
        audio_files.decode(source.path.name), audio_files.decode(source.visitor_path.name)))


def _discard(stored: audio_files.StoredAudio) -> None:
    (get_settings().audio_dir / stored.storage_name).unlink(missing_ok=True)


def _begin(
    db: Session, request, user: User, source: Source, stored, phone: Telephone
) -> LiveFeedSession:
    limit = get_settings().max_live_minutes
    if stored.duration_seconds > limit * 60:
        raise AudioRejected(f"Simulated monitoring takes recordings of up to {limit} minutes.")
    sounds, layout, warning = audio_files.decode_channels(
        stored.storage_name, source.layout or phone.channel_layout)
    channels = calls.channels(sounds, layout)
    now = utcnow()
    session = LiveFeedSession(
        code=stored.storage_name[:32],  # replaced below, once the database has numbered it
        name=source.title, source=RecordingSource.SIMULATED_LIVE,
        authorization_reference=source.authorization_reference, status=SessionStatus.ACTIVE,
        started_by_id=user.id, started_at=now, heard_seconds=0, is_demo=source.is_demo,
        telephone_id=phone.id,
    )
    db.add(session)
    db.flush()
    session.code = f"LIVE-{now.year}-{session.id:04d}"
    recording = Recording(
        code=stored.storage_name[:32], title=source.title, telephone_id=phone.id,
        location=phone.location or source.location, facility=phone.prison,
        source=RecordingSource.SIMULATED_LIVE, status=RecordingStatus.PROCESSING,
        stage="transcribing", progress=0.0, language=source.language,
        duration_seconds=round(sounds[0].size / SAMPLE_RATE, 2),
        waveform=audio_files.waveform(np.maximum.reduce([np.abs(sound) for sound in sounds])),
        channel_layout=layout, channels=channels, notice=warning,
        storage_name=stored.storage_name, original_filename=source.filename,
        mime_type=stored.mime_type, size_bytes=stored.size_bytes, sha256=stored.sha256,
        authorization_reference=source.authorization_reference,
        live_session_id=session.id, uploaded_by_id=user.id, is_demo=source.is_demo,
        recorded_at=now, created_at=now,
    )
    db.add(recording)
    db.flush()
    recording.code = f"REC-{now.year}-{recording.id:04d}"
    audit.record(
        db, request, "live.started", user_id=user.id, entity_type="live", entity_id=session.code,
        detail={"source": source.origin, "recording": recording.code, "telephone": phone.code,
                "authorization": source.authorization_reference},
    )
    db.commit()
    monitor = _monitors[session.code] = Monitor(session, recording, [
        Channel(row.position, row.side, sound,
                speakers.Separator() if row.attribution == calls.BY_VOICE else None)
        for row, sound in zip(channels, sounds, strict=True)
    ])
    if get_settings().run_worker:
        monitor.run()
    return session


def can_control(session: LiveFeedSession, user: User) -> bool:
    return session.started_by_id == user.id or is_senior(user)


def _running(session: LiveFeedSession, user: User) -> Monitor:
    if not can_control(session, user):
        raise Refused(403, "Only the officer who started this session, or a senior officer, "
                           "can control it.")
    monitor = find(session.code)
    if session.status != SessionStatus.ACTIVE or monitor is None:
        raise Refused(409, "This session has ended.")
    if monitor.closing:
        raise Refused(409, "All of the audio has been heard. The session is finishing.")
    return monitor


def _log(db: Session, request, session: LiveFeedSession, user: User, action: str, heard: float):
    session.heard_seconds = round(heard, 2)
    audit.record(db, request, f"live.{action}", user_id=user.id, entity_type="live",
                 entity_id=session.code, detail={"at_seconds": round(heard, 1)})


def pause(db: Session, request, session: LiveFeedSession, user: User) -> None:
    monitor = _running(session, user)
    if session.paused_at:
        raise Refused(409, "This session is already paused.")
    if monitor.feed_lost_at is not None:
        raise Refused(409, "The audio feed is disconnected, so there is nothing to pause.")
    monitor.clock.stop()
    session.paused_at = utcnow()
    _log(db, request, session, user, "paused", monitor.clock.read())


def resume(db: Session, request, session: LiveFeedSession, user: User) -> None:
    monitor = _running(session, user)
    if not session.paused_at:
        raise Refused(409, "This session is not paused.")
    if monitor.feed_lost_at is not None:
        raise Refused(409, "The audio feed is disconnected. Connect it first.")
    session.paused_at = None
    _log(db, request, session, user, "resumed", monitor.clock.read())
    monitor.clock.start()


def stop(db: Session, request, session: LiveFeedSession, user: User) -> None:
    """End early. What was already heard is still transcribed and analyzed."""
    monitor = _running(session, user)
    monitor.clock.stop()
    session.paused_at = None
    _log(db, request, session, user, "stopped", monitor.clock.read())
    monitor.stopped = True


def _mark_failed(session: LiveFeedSession, recording: Recording | None, message: str) -> None:
    session.status, session.error_message = SessionStatus.FAILED, message
    session.paused_at = None
    if recording:
        recording.status = RecordingStatus.FAILED
        recording.stage = recording.progress = None
        recording.error_message = message


def recover() -> None:
    """After a restart no session is running, whatever the database still says."""
    if not get_settings().run_worker:
        return
    with SessionLocal() as db:
        for session in db.scalars(
            select(LiveFeedSession).where(LiveFeedSession.status == SessionStatus.ACTIVE)
        ):
            _mark_failed(session, session.recording, SERVER_STOPPED)
            session.ended_at = utcnow()
            audit.record(db, None, "live.failed", entity_type="live", entity_id=session.code,
                         detail={"reason": SERVER_STOPPED}, success=False)
        db.commit()
