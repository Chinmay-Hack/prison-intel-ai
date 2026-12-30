"""Real calls between two phones that joined with a QR code.

The officer starts a call on a station and gets two QR codes, one for each side. Each holds a random
token that fits this call and this side only, works for one phone and dies with the call. Whoever
scans it may join, so only the officer in control ever gets to see them. Each side has room for one
phone, and the way it joined decides its role. When both are there, they talk to each other directly over WebRTC.
Each phone also sends the sound of its own microphone here, so the two sides arrive on two channels
that nobody has to tell apart. From there on it is the same Monitor as in live.py.

This cannot listen to ordinary phone calls. Both people opened a page, read that the call is
recorded and monitored, and tapped Join.

Time: a call has one clock, on this computer. Each phone measures how far its own clock is away
from it and says for every piece of sound when in the call it was recorded.
"""

import hmac
import io
import logging
import secrets
import shutil
import threading
import time
import wave
from collections import deque
from dataclasses import dataclass, field, replace
from pathlib import Path

import av
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.config import get_settings
from app.core.security import hash_token
from app.db import SessionLocal, utcnow
from app.models import (
    CallParticipant, ChannelLayout, LiveFeedSession, Recording, RecordingSource, RecordingStatus,
    SessionStatus, Side, SpeakerChannel, Telephone, User,
)
from app.services import audio_files, audit, calls, live, speech
from app.services.audio_files import SAMPLE_RATE, AudioRejected
from app.services.live import Clock, Spoken
from app.services.reviews import Refused

logger = logging.getLogger("uvicorn.error")

SIDES = (Side.PRISON, Side.VISITOR)
NAMES = {Side.PRISON: "prisoner side", Side.VISITOR: "visitor side"}

ABSENT_SECONDS = 5.0  # a phone that says nothing for this long has lost its connection
GIVE_UP_SECONDS = 60.0  # and after this long the call is over
PATIENCE_SECONDS = 8.0  # the other side's text waits this long for sound that is still missing
LAST_SOUND_SECONDS = 3.0  # what is on its way when the call ends may still arrive
SNAP_SECONDS = 0.2  # smaller differences are inaccurate clocks, not missing sound
SAVE_EVERY_SECONDS = 10.0
BLOCK = int(SAVE_EVERY_SECONDS) * SAMPLE_RATE

LEVEL_SECONDS = 0.25  # one bar of the sound indicator
LEVEL_BARS = 100
AUDIBLE = 0.01  # loudness (RMS) above which an indicator shows sound

SAME_SOUND = 0.8  # how alike the ups and downs of two channels are when both hear one voice
CLEARLY_LOUDER = 2.0
LONGEST_LAG = 0.5
BOTH_HEARD = (
    "Both phones picked up the same voice, probably because they are close together. Such words "
    "are shown once: with the side that is clearly louder, otherwise as unknown."
)


class Unwelcome(Exception):
    """This phone may not do that. The text is safe to show on it."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


NOT_VALID = "Your place in this call is not valid any more. Please contact the prison officer."
# The same for every reason, so nobody learns whether there is a call.
NO_QR = "This QR code does not work any more. Please ask the prison officer for a new one."


class Track:
    """The sound of one side on the clock of the call. What never arrived stays silent."""

    def __init__(self, seconds: float):
        self.samples = np.zeros(int(seconds * SAMPLE_RATE), dtype=np.float32)
        self.end = 0  # samples up to here have arrived, apart from the gaps
        self.missing = 0  # samples in those gaps
        self.changed: set[int] = set()  # blocks not saved yet
        self._levels: list[float] = []

    @property
    def end_seconds(self) -> float:
        return self.end / SAMPLE_RATE

    def place(self, start_seconds: float, sound: np.ndarray) -> float:
        """Add a piece of sound. Returns the second in the call where it was put."""
        start = round(start_seconds * SAMPLE_RATE)
        if start < 0 < self.samples.size and self.end == 0:  # recorded before the call began
            sound, start = sound[-start:], 0
        if start - self.end <= SNAP_SECONDS * SAMPLE_RATE:
            start = self.end
        else:
            self.missing += start - self.end
        sound = sound[:max(0, self.samples.size - start)]
        if sound.size:
            self.samples[start:start + sound.size] = sound
            self.end = start + sound.size
            self.changed |= set(range(start // BLOCK, (self.end - 1) // BLOCK + 1))
        return start / SAMPLE_RATE

    def levels(self) -> list[float]:
        """Loudness of the newest seconds, oldest first."""
        size = int(LEVEL_SECONDS * SAMPLE_RATE)
        while (len(self._levels) + 1) * size <= self.end:
            self._levels.append(_loudness(self.samples[len(self._levels) * size:][:size]))
        return self._levels[-LEVEL_BARS:]


def _loudness(sound: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(sound)))) if sound.size else 0.0


@dataclass
class Phone:
    """One end of the call, whichever phone holds it now."""

    side: Side
    track: Track
    token: str = ""  # in the QR code of this side. Empty once a phone has used it
    expires: float = 0.0
    key_hash: str | None = None  # known only to the phone that joined
    ready: bool = False  # its page is open and has a microphone
    seen: float = 0.0
    link: str = "new"  # what the phone says about its direct connection to the other one
    dropped_seconds: float = 0.0  # sound the phone itself had to give up
    last_piece: int = -1
    resampler: av.AudioResampler | None = None
    rate: int = SAMPLE_RATE
    was_absent: bool = False
    interruptions: int = 0
    mail: deque = field(default_factory=lambda: deque(maxlen=400))

    @property
    def free(self) -> bool:
        return self.key_hash is None and time.monotonic() <= self.expires

    @property
    def present(self) -> bool:
        return self.ready and time.monotonic() - self.seen < ABSENT_SECONDS

    def state(self) -> str:
        if self.key_hash is None:
            return "expired" if time.monotonic() > self.expires else "waiting"
        if self.present:
            return "connected"
        return "reconnecting" if self.ready else "joining"

    def open_place(self) -> None:
        """One phone can join here for the next minutes. Whoever had the place is out."""
        self.token = secrets.token_urlsafe(16)
        self.expires = time.monotonic() + get_settings().phone_join_minutes * 60
        self.key_hash, self.ready, self.link = None, False, "new"
        self.mail.clear()


class PhoneMonitor(live.Monitor):
    """Listens to the two channels while they are being filled."""

    simulated = False

    def __init__(self, call: "PhoneCall", session: LiveFeedSession, recording: Recording):
        super().__init__(session, recording, [
            live.Channel(position, side, call.phones[side].track.samples)
            for position, side in enumerate(SIDES)
        ])
        self.call = call
        self.clock = Clock(get_settings().max_live_minutes * 60)
        self.ended_at: float | None = None
        self.late_seconds = 0.0

    @property
    def closing(self) -> bool:
        # The clock alone would never say so for a call that ended at the moment it began.
        return self.ended_at is not None or super().closing

    def end(self, reason: str) -> None:
        """The conversation is over. Everything said so far is still worked on."""
        if self.ended_at is None:
            self.clock.stop()
            self.clock.duration = max(self.clock.read(), 0.1)
            self.end_reason, self.ended_at = reason, time.monotonic()
            self.touch()

    # --- sound that is still on its way

    def _track(self, channel: live.Channel) -> Track:
        return self.call.phones[channel.side].track

    def _nothing_more(self) -> bool:
        if not self.closing:
            return False
        if self.ended_at is None:
            self.end("time_limit")
        waited = time.monotonic() - self.ended_at
        return waited >= LAST_SOUND_SECONDS or all(
            self._track(channel).end_seconds >= self.clock.duration - SNAP_SECONDS
            for channel in self.channels)

    def _arrived(self, channel: live.Channel, heard: float) -> float:
        if self._nothing_more():
            return heard
        return min(heard, max(
            self._track(channel).end_seconds, heard - PATIENCE_SECONDS, channel.looked_to))

    def _progress(self) -> None:
        return None  # nobody knows how long a call will be

    def _is_due(self) -> bool:
        if self._nothing_more():
            return True
        heard = self.clock.read()
        arrived = min(self._arrived(channel, heard) for channel in self.channels)
        return arrived - self._looked_to >= live.CHUNK_SECONDS

    def heard_from(self, side: Side, start: float, seconds: float) -> None:
        channel = self.channels[SIDES.index(side)]
        if start < channel.looked_to - SNAP_SECONDS:
            self.late_seconds += min(seconds, channel.looked_to - start)
        self.touch()

    def _language_hint(self) -> dict:
        """Kannada until the call shows something else. Short words are often heard as English."""
        return {"usual": max(self._spoken_time, key=self._spoken_time.get, default="kn")}

    # --- one voice in both phones

    def _store(self, spoken: list[Spoken]) -> None:
        super()._store(self._told_apart(spoken))

    def _told_apart(self, spoken: list[Spoken]) -> list[Spoken]:
        """Two phones in one room both hear whoever speaks. Then the channel proves little."""
        louder = [(self._compare(item), item) for item in spoken]
        kept = [item for times, item in louder if times is None or times >= CLEARLY_LOUDER]
        for times, item in louder:
            if times is None or times >= CLEARLY_LOUDER:
                continue
            self._note_both()
            # The same words may be there already, from the phone that heard them better.
            if not any(self._overlaps(item, other) for other in (*kept, *self.lines[-6:])):
                kept.append(replace(item, side=Side.UNKNOWN))
        return sorted(kept, key=lambda item: item.line.start)

    @staticmethod
    def _overlaps(item: Spoken, other) -> bool:
        if isinstance(other, Spoken):
            other_channel, start, end = other.channel != item.channel, other.line.start, other.line.end
        else:
            other_channel, start, end = other.speaker != item.side.value, other.start, other.end
        shared = min(end, item.line.end) - max(start, item.line.start)
        return other_channel and shared >= 0.5 * min(end - start, item.line.end - item.line.start)

    def _note_both(self) -> None:
        if BOTH_HEARD not in (self.notice or ""):
            self.notice = " ".join(filter(None, (self.notice, BOTH_HEARD)))

    def _compare(self, item: Spoken) -> float | None:
        """How much louder the line is on its own channel. None: the other one hears no such voice."""
        start, end = int(item.line.start * SAMPLE_RATE), int(item.line.end * SAMPLE_RATE)
        own = self.channels[item.channel].samples[start:end]
        other = self.channels[1 - item.channel].samples
        step = SAMPLE_RATE // 40  # 25 ms
        if own.size < 16 * step or _loudness(other[start:end]) < 1e-4:
            return None
        lag = int(LONGEST_LAG * 40)
        mine = _outline(own, step)
        first = max(0, start - lag * step)
        theirs = _outline(other[first:end + lag * step], step)
        best = 0.0
        for shift in range(0, max(1, theirs.size - mine.size + 1)):
            part = theirs[shift:shift + mine.size]
            if part.size == mine.size and part.std() > 0 and mine.std() > 0:
                best = max(best, float(np.corrcoef(mine, part)[0, 1]))
        if best < SAME_SOUND:
            return None
        return _loudness(own) / (_loudness(other[start:end]) or 1e-9)

    # --- the recording

    def _keep_audio(self, db: Session, recording: Recording) -> None:
        call = self.call
        self.end("failed")  # when it already ended this changes nothing
        for side, phone in call.phones.items():
            tail = self.clock.duration - phone.track.end_seconds
            if tail > 1:
                phone.track.missing += int(tail * SAMPLE_RATE)
            missing = phone.track.missing / SAMPLE_RATE
            if missing >= 1:
                self.interruptions.append(
                    f"{missing:.0f} seconds of the {NAMES[side]} never arrived and are silent.")
        if self.late_seconds >= 1:
            self.interruptions.append(
                f"{self.late_seconds:.0f} seconds arrived too late for the live transcript. They "
                "are in the recording: process it again to read them.")
        notes = [note for note in self.interruptions if note not in (recording.notice or "")]
        length = int(self.clock.duration * SAMPLE_RATE)
        try:
            _store_audio(recording, [
                call.phones[side].track.samples[:length] for side in SIDES])
            call.saved = True
        except Exception:
            logger.exception("The recording of %s could not be stored", self.code)
            notes.append("The recording could not be stored completely. The transcript is kept.")
        recording.notice = " ".join(filter(None, (recording.notice, *notes))) or None
        db.flush()

    def _close(self, db: Session, session: LiveFeedSession, action, detail, success=True) -> None:
        super()._close(db, session, action, detail, success)
        self.call.closed(session.end_reason or "failed")


def _outline(sound: np.ndarray, step: int) -> np.ndarray:
    whole = sound[:sound.size // step * step].reshape(-1, step)
    return np.sqrt(np.mean(np.square(whole), axis=1))


def _store_audio(recording: Recording, sounds: list[np.ndarray]) -> None:
    stored = audio_files.store_upload(io.BytesIO(audio_files.join_sides(*sounds)))
    recording.storage_name, recording.mime_type = stored.storage_name, stored.mime_type
    recording.size_bytes, recording.sha256 = stored.size_bytes, stored.sha256
    recording.duration_seconds = stored.duration_seconds
    recording.waveform = audio_files.waveform(np.maximum(*(np.abs(sound) for sound in sounds)))
    loudest = max(float(np.abs(sound).max(initial=0)) for sound in sounds) or 1.0
    for channel, sound in zip(recording.channels, sounds, strict=True):
        channel.waveform = audio_files.waveform(sound, loudest=loudest)


class PhoneCall:
    """One call from the moment the officer starts it, before anybody has joined."""

    def __init__(self, session: LiveFeedSession, phone: Telephone):
        self.code = session.code
        self.session_id = session.id
        self.telephone_id, self.telephone_code = phone.id, phone.code
        self.started_by_id = session.started_by_id
        seconds = get_settings().max_live_minutes * 60
        self.phones = {side: Phone(side, Track(seconds)) for side in SIDES}
        for one in self.phones.values():
            one.open_place()
        self.monitor: PhoneMonitor | None = None
        self.over: str | None = None
        self.saved = False
        self.round = 0  # every new attempt to connect the phones has a number
        self.listeners: set[int] = set()  # officers whose listening is already in the audit log
        self._waiting_version = 0
        self._mail_number = 0
        self._last_save = time.monotonic()
        self.lock = threading.RLock()

    @property
    def version(self) -> int:
        return self._waiting_version + (self.monitor.version if self.monitor else 0)

    def touch(self) -> None:
        self._waiting_version += 1

    def other(self, side: Side) -> Phone:
        return self.phones[SIDES[1 - SIDES.index(side)]]

    # --- the phones

    def claim(self, side: Side, request=None) -> str:
        """The first phone that joins gets the place. Its key is never shown again."""
        with self.lock:
            phone, key = self.phones[side], secrets.token_urlsafe(32)
            phone.key_hash, phone.seen = hash_token(key), time.monotonic()
            phone.token = ""
            phone.last_piece, phone.resampler = -1, None
            with SessionLocal() as db:
                row = _participant(db, self.session_id, side)
                row.joined_at, row.left_at = row.joined_at or utcnow(), None
                audit.record(db, request, "live.phone_joined", entity_type="live",
                             entity_id=self.code, detail={"side": side.value})
                db.commit()
            self.touch()
            return key

    def reopen(self, side: Side) -> None:
        with self.lock:
            self.phones[side].open_place()
            self.other(side).link = "new"
            self.touch()

    def get_ready(self, side: Side) -> None:
        """The page has its microphone, or wants to connect to the other phone again."""
        with self.lock:
            phone = self.phones[side]
            phone.ready, phone.seen = True, time.monotonic()
            if all(one.present for one in self.phones.values()):
                if self.monitor is None:
                    self._begin()
                self.round += 1
                for one in self.phones.values():
                    one.link = "connecting"
                    self._send(one, "connect", {"calls": one.side == Side.PRISON}, self.round)
            self.touch()

    def _send(self, phone: Phone, kind: str, data, number: int) -> None:
        self._mail_number += 1
        phone.mail.append({"id": self._mail_number, "type": kind, "round": number, "data": data})

    def pass_on(self, side: Side, kind: str, data, number: int) -> None:
        """What the phones must tell each other to connect directly. It holds no conversation."""
        with self.lock:
            if self.monitor and not self.over and number == self.round:
                self._send(self.other(side), kind, data, number)

    def report(self, side: Side, link: str, dropped_seconds: float) -> None:
        with self.lock:
            phone = self.phones[side]
            phone.seen = time.monotonic()
            if (phone.link, phone.dropped_seconds) != (link, dropped_seconds):
                phone.link, phone.dropped_seconds = link, dropped_seconds
                self.touch()

    @property
    def seconds(self) -> float | None:
        """Where the call is now. None before both phones are there."""
        return self.monitor.clock.read() if self.monitor else None

    def hear(self, side: Side, number: int, start: float, rate: int, raw: bytes) -> None:
        """A piece of sound. The phone repeats a piece until it is confirmed, so ignore repeats."""
        with self.lock:
            phone, monitor = self.phones[side], self.monitor
            phone.seen = time.monotonic()
            if monitor is None or number <= phone.last_piece:
                return
            if monitor.ended_at and time.monotonic() - monitor.ended_at > LAST_SOUND_SECONDS:
                return
            sound = np.frombuffer(raw, dtype="<i2")
            if rate != SAMPLE_RATE:
                if phone.resampler is None or phone.rate != rate:
                    phone.rate = rate
                    phone.resampler = av.AudioResampler(
                        format="s16", layout="mono", rate=SAMPLE_RATE)
                frame = av.AudioFrame.from_ndarray(sound.reshape(1, -1), "s16", "mono")
                frame.sample_rate = rate
                parts = [piece.to_ndarray().reshape(-1) for piece in phone.resampler.resample(frame)]
                sound = np.concatenate(parts) if parts else np.zeros(0, dtype=np.int16)
            phone.last_piece = number
            # A phone cannot have heard the future. Its clock is wrong then.
            start = min(start, max(0.0, monitor.clock.read() - sound.size / SAMPLE_RATE + 1.0))
            placed = phone.track.place(start, sound.astype(np.float32) / 32768.0)
            monitor.heard_from(side, placed, sound.size / SAMPLE_RATE)

    # --- begin and end

    def _begin(self) -> None:
        with SessionLocal() as db:
            session = db.get(LiveFeedSession, self.session_id)
            station = db.get(Telephone, self.telephone_id)
            now = utcnow()
            recording = Recording(
                code=secrets.token_hex(16), title=session.name, telephone_id=station.id,
                location=station.location, facility=station.prison,
                source=RecordingSource.AUTHORIZED_LIVE, status=RecordingStatus.PROCESSING,
                stage="transcribing", duration_seconds=0, channel_layout=ChannelLayout.PRISON_FIRST,
                channels=[SpeakerChannel(position=position, side=side, attribution=calls.BY_CHANNEL)
                          for position, side in enumerate(SIDES)],
                authorization_reference=session.authorization_reference,
                live_session_id=session.id, uploaded_by_id=session.started_by_id,
                is_demo=session.is_demo, recorded_at=now, created_at=now,
            )
            db.add(recording)
            db.flush()
            recording.code = f"REC-{now.year}-{recording.id:04d}"
            audit.record(db, None, "live.connected", entity_type="live", entity_id=self.code,
                         detail={"recording": recording.code})
            db.commit()
            self.monitor = PhoneMonitor(self, session, recording)
        live._monitors[self.code] = self.monitor
        live.waiting.pop(self.code, None)
        if get_settings().run_worker:
            self.monitor.run()

    def end(self, reason: str) -> None:
        """Hang up. The transcript and the analysis are finished afterwards."""
        with self.lock:
            if self.over:
                return
            self.over = reason
            for phone in self.phones.values():
                phone.token = ""
                self._send(phone, "ended", {"reason": reason}, self.round)
            if self.monitor:
                self.monitor.end(reason)
                return
            with SessionLocal() as db:
                session = db.get(LiveFeedSession, self.session_id)
                session.status, session.end_reason = SessionStatus.ENDED, reason
                session.ended_at = utcnow()
                audit.record(db, None, "live.ended", entity_type="live", entity_id=self.code,
                             detail={"reason": reason})
                db.commit()
            live.waiting.pop(self.code, None)
            self.closed(reason)

    def closed(self, reason: str) -> None:
        """Nothing is left to do. The phones may still ask for a moment how it ended."""
        with self.lock:
            if self.over is None:  # the monitor failed while the phones were talking
                self.over = reason
                for phone in self.phones.values():
                    phone.token = ""
                    self._send(phone, "ended", {"reason": reason}, self.round)
            with SessionLocal() as db:
                for side, phone in self.phones.items():
                    row = _participant(db, self.session_id, side)
                    row.left_at = utcnow() if row.joined_at else None
                    row.interruptions = phone.interruptions
                    row.missing_seconds = round(phone.track.missing / SAMPLE_RATE, 1)
                db.commit()
            if self.saved:
                shutil.rmtree(_parts_folder(self.code), ignore_errors=True)
            self.touch()
        threading.Timer(30, lambda: _calls.pop(self.code, None)).start()

    # --- once a second

    def tick(self) -> None:
        now = time.monotonic()
        with self.lock:
            if self.over:
                return
            if self.monitor is None:
                waits = [one for one in self.phones.values() if one.key_hash is None]
                if waits and all(now > one.expires for one in waits):
                    self.end("not_joined")
                return
            if self.monitor.closing:
                self.end("time_limit")
                return
            for phone in self.phones.values():
                absent = not phone.present
                if absent != phone.was_absent:
                    phone.was_absent = absent
                    phone.interruptions += absent
                    self.touch()
                since = max(phone.seen, phone.expires - get_settings().phone_join_minutes * 60)
                if absent and now - since > GIVE_UP_SECONDS:
                    self.end("lost")
                    return
        if now - self._last_save >= SAVE_EVERY_SECONDS:
            self.save_parts()

    def save_parts(self) -> None:
        """Encrypted pieces on disk, so a crash costs seconds and not the whole recording."""
        self._last_save = time.monotonic()
        folder = _parts_folder(self.code)
        with self.lock:
            blocks = set().union(*(one.track.changed for one in self.phones.values()))
            for one in self.phones.values():
                one.track.changed.clear()
        folder.mkdir(parents=True, exist_ok=True)
        for block in sorted(blocks):
            both = np.column_stack([
                self.phones[side].track.samples[block * BLOCK:(block + 1) * BLOCK]
                for side in SIDES])
            crypto.write_file(folder / f"{block:05d}", (both * 32767).astype("<i2").tobytes())

    def watch(self) -> None:
        threading.Thread(target=speech.warm_up, name="speech warm-up", daemon=True).start()
        while not self.over:
            time.sleep(1)
            try:
                self.tick()
            except Exception:
                logger.exception("Watching %s failed", self.code)


def _parts_folder(code: str) -> Path:
    return get_settings().audio_dir / "unfinished" / code


def _participant(db: Session, session_id: int, side: Side) -> CallParticipant:
    return db.scalar(select(CallParticipant).where(
        CallParticipant.live_session_id == session_id, CallParticipant.side == side))


# --- All calls ------------------------------------------------------------------------

_calls: dict[str, PhoneCall] = {}


def find(code: str) -> PhoneCall | None:
    return _calls.get(code)


def start(db: Session, request, user: User, phone: Telephone) -> LiveFeedSession:
    """Open a call on this station. It begins once both phones have joined."""
    from app.services import phone_door

    if not phone_door.is_open():
        raise Refused(409, "Phones cannot join at the moment: " + phone_door.problem())
    with live._starting:
        live.check_room(phone)
        now = utcnow()
        session = LiveFeedSession(
            code=secrets.token_hex(16), name=f"Call on {phone.code}",
            source=RecordingSource.AUTHORIZED_LIVE, status=SessionStatus.ACTIVE,
            authorization_reference=phone.authorization_reference, started_by_id=user.id,
            started_at=now, is_demo=phone.is_demo, telephone_id=phone.id,
        )
        db.add(session)
        db.flush()
        session.code = f"LIVE-{now.year}-{session.id:04d}"
        db.add_all(CallParticipant(live_session_id=session.id, side=side) for side in SIDES)
        audit.record(db, request, "live.started", user_id=user.id, entity_type="live",
                     entity_id=session.code, detail={
                         "source": "two phones", "telephone": phone.code,
                         "authorization": phone.authorization_reference})
        db.commit()
        call = _calls[session.code] = PhoneCall(session, phone)
        live.waiting[session.code] = phone.id
    if get_settings().run_worker:
        threading.Thread(target=call.watch, name=f"{call.code} watch", daemon=True).start()
    return session


def controlled(session: LiveFeedSession, user: User) -> PhoneCall:
    if not live.can_control(session, user):
        raise Refused(403, "Only the officer who started this call, or a senior officer, "
                           "can do this.")
    call = find(session.code)
    if call is None or call.over:
        raise Refused(409, "This call has ended.")
    return call


def end(db: Session, request, session: LiveFeedSession, user: User) -> None:
    call = controlled(session, user)
    audit.record(db, request, "live.stopped", user_id=user.id, entity_type="live",
                 entity_id=session.code, detail={"at_seconds": round(call.seconds or 0, 1)})
    db.commit()
    call.end("officer_ended" if call.monitor else "cancelled")


def reopen(db: Session, request, session: LiveFeedSession, user: User, side: Side) -> PhoneCall:
    call = controlled(session, user)
    call.reopen(side)
    _participant(db, session.id, side).links_issued += 1
    audit.record(db, request, "live.place_reopened", user_id=user.id, entity_type="live",
                 entity_id=session.code, detail={"side": side.value})
    db.commit()
    return call


def sound(call: PhoneCall, start: float, seconds: float) -> bytes:
    """Both sides mixed, for an officer who listens. Only what has already arrived."""
    until = min(phone.track.end for phone in call.phones.values())
    newest = max(phone.track.end for phone in call.phones.values())
    if newest - until > SAMPLE_RATE:  # one phone is silent or gone, so do not wait for it
        until = newest
    first = max(0, int(start * SAMPLE_RATE))
    last = min(until, first + int(seconds * SAMPLE_RATE))
    tracks = [phone.track.samples[first:max(first, last)] for phone in call.phones.values()]
    mixed = np.clip(tracks[0] + tracks[1], -1, 1)
    out = io.BytesIO()
    with wave.open(out, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(SAMPLE_RATE)
        file.writeframes((mixed * 32767).astype("<i2").tobytes())
    return out.getvalue()


# --- For the pages of the phones --------------------------------------------------------

def by_token(side: Side, token: str) -> tuple[PhoneCall, Phone]:
    """The call and the place a QR code belongs to, as long as that place is free."""
    for call in list(_calls.values()):
        phone = call.phones[side]
        if (token and phone.token and hmac.compare_digest(phone.token.encode(), token.encode())
                and phone.free and not call.over):
            return call, phone
    raise Unwelcome(404, NO_QR)


def claim(side: Side, token: str, request=None) -> tuple[str, PhoneCall, Phone]:
    call, _ = by_token(side, token)
    with call.lock:
        _, phone = by_token(side, token)  # another phone may have been faster
        return call.claim(side, request), call, phone


def by_key(key: str) -> tuple[PhoneCall, Phone]:
    wanted = hash_token(key) if key else ""
    for call in list(_calls.values()):
        for phone in call.phones.values():
            if phone.key_hash and hmac.compare_digest(phone.key_hash, wanted):
                return call, phone
    raise Unwelcome(401, NOT_VALID)


def recover() -> None:
    """After a crash, put the recording together from its saved pieces. Runs before live.recover."""
    root = _parts_folder("")
    if not get_settings().run_worker or not root.is_dir():
        return
    with SessionLocal() as db:
        for folder in sorted(path for path in root.iterdir() if path.is_dir()):
            session = db.scalar(select(LiveFeedSession).where(LiveFeedSession.code == folder.name))
            recording = session.recording if session else None
            pieces = sorted(path for path in folder.iterdir() if path.suffix != ".part")
            if recording is None or recording.storage_name or not pieces:
                continue
            try:
                length = (int(pieces[-1].name) + 1) * BLOCK
                both = np.zeros((length, 2), dtype=np.float32)
                for path in pieces:
                    part = np.frombuffer(crypto.read_file(path), dtype="<i2").reshape(-1, 2)
                    at = int(path.name) * BLOCK
                    both[at:at + len(part)] = part / 32768.0
                spoken = np.flatnonzero(np.abs(both).max(axis=1))
                both = both[:max(int(spoken[-1]) + 1 if spoken.size else 0, SAMPLE_RATE)]
                _store_audio(recording, [both[:, 0], both[:, 1]])
                db.commit()
            except (OSError, ValueError, AudioRejected, crypto.KeyProblem):
                db.rollback()
                logger.exception("The unfinished recording of %s could not be saved", folder.name)
                continue
            shutil.rmtree(folder, ignore_errors=True)
            logger.info("The unfinished recording of %s was saved", folder.name)
