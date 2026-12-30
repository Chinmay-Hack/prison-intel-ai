"""Validate and store uploaded audio.

The file type is decided from its first bytes, never from the name or the type the browser
claims. The decoder is then told which format to expect, so a playlist or other crafted file
cannot make it open something else.

The file is checked in memory and only ever written to disk encrypted.
"""

import hashlib
import io
import uuid
import wave
from dataclasses import dataclass
from typing import BinaryIO

import av
import numpy as np

from app.core import crypto
from app.core.config import get_settings
from app.models import ChannelLayout

SAMPLE_RATE = 16_000
WAVEFORM_POINTS = 800
MIN_SECONDS = 1.0
SEPARATE = {ChannelLayout.PRISON_FIRST, ChannelLayout.VISITOR_FIRST}
ONE_CHANNEL = (
    "This audio was declared to have a channel for each side, but it has only one. It was handled "
    "as a mixed recording."
)
SAME_SOUND = (
    "Both channels of this audio carry the same sound, so the two sides cannot be told apart by "
    "channel. It was handled as a mixed recording."
)
SUPPORTED_EXTENSIONS = ("wav", "mp3", "m4a", "ogg", "flac", "webm", "aac")


class AudioRejected(Exception):
    """The message is written for the person uploading and is safe to show."""


@dataclass(frozen=True)
class AudioFormat:
    demuxer: str
    mime_type: str
    extension: str


@dataclass(frozen=True)
class StoredAudio:
    storage_name: str
    mime_type: str
    size_bytes: int
    sha256: str
    duration_seconds: float


def detect_format(head: bytes) -> AudioFormat | None:
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return AudioFormat("wav", "audio/wav", "wav")
    if head[:4] == b"fLaC":
        return AudioFormat("flac", "audio/flac", "flac")
    if head[:4] == b"OggS":
        return AudioFormat("ogg", "audio/ogg", "ogg")
    if head[4:8] == b"ftyp":
        return AudioFormat("mp4", "audio/mp4", "m4a")
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return AudioFormat("matroska", "audio/webm", "webm")
    if head[:3] == b"ID3":
        return AudioFormat("mp3", "audio/mpeg", "mp3")
    if len(head) > 1 and head[0] == 0xFF:
        if head[1] & 0xF6 == 0xF0:
            return AudioFormat("aac", "audio/aac", "aac")
        if head[1] & 0xE0 == 0xE0 and head[1] & 0x06:
            return AudioFormat("mp3", "audio/mpeg", "mp3")
    return None


def _probe_seconds(data: bytes, audio_format: AudioFormat) -> float:
    """Decode the start of the file to prove it holds audio, and read its length."""
    try:
        with av.open(io.BytesIO(data), format=audio_format.demuxer) as container:
            if not container.streams.audio:
                raise AudioRejected("This file has no audio track.")
            stream = container.streams.audio[0]
            if next(container.decode(stream), None) is None:
                raise AudioRejected("This file has no audio in it.")
            if stream.duration and stream.time_base:
                return float(stream.duration * stream.time_base)
            return container.duration / av.time_base if container.duration else 0.0
    except (av.error.FFmpegError, ValueError) as error:
        raise AudioRejected("This file is damaged or is not really audio.") from error


def store_upload(source: BinaryIO) -> StoredAudio:
    settings = get_settings()
    settings.audio_dir.mkdir(parents=True, exist_ok=True)
    limit = settings.max_upload_mb * 1024 * 1024

    audio_format = detect_format(source.read(16))
    if audio_format is None:
        raise AudioRejected(
            "This is not a supported audio file. Use WAV, MP3, M4A, OGG, FLAC, WebM or AAC."
        )
    source.seek(0)

    name = f"{uuid.uuid4().hex}.{audio_format.extension}"
    data = source.read(limit + 1)
    if len(data) > limit:
        raise AudioRejected(f"This file is larger than {settings.max_upload_mb} MB.")
    seconds = _probe_seconds(data, audio_format)
    if seconds > settings.max_audio_minutes * 60:
        raise AudioRejected(f"This recording is longer than {settings.max_audio_minutes} minutes.")
    crypto.write_file(settings.audio_dir / name, data)
    return StoredAudio(
        name, audio_format.mime_type, len(data), hashlib.sha256(data).hexdigest(), round(seconds, 2)
    )


def decode(storage_name: str) -> np.ndarray:
    """The whole recording as 16 kHz mono samples between -1 and 1."""
    return _decode(storage_name, 1)[:, 0]


def decode_channels(
    storage_name: str, layout: ChannelLayout | None
) -> tuple[list[np.ndarray], ChannelLayout | None, str | None]:
    """The two sides of a call apart, when the source really keeps them apart.

    Returns the channels, the layout that turned out to be true, and what the reader should know.
    """
    if layout not in SEPARATE:
        return [decode(storage_name)], layout, None
    if _channel_count(storage_name) != 2:
        return [decode(storage_name)], ChannelLayout.MIXED, ONE_CHANNEL
    both = _decode(storage_name, 2)
    left, right = both[:, 0], both[:, 1]
    if np.abs(left - right).max() < 0.01:
        return [left], ChannelLayout.MIXED, SAME_SOUND
    return [np.ascontiguousarray(left), np.ascontiguousarray(right)], layout, None


def _channel_count(storage_name: str) -> int:
    data = _open(storage_name)
    audio_format = detect_format(data.read(16))
    data.seek(0)
    try:
        with av.open(data, format=audio_format.demuxer) as container:
            return container.streams.audio[0].codec_context.layout.nb_channels
    except (av.error.FFmpegError, ValueError) as error:
        raise AudioRejected("The audio could not be decoded. The file may be damaged.") from error


def join_sides(prison: np.ndarray, visitor: np.ndarray) -> bytes:
    """One stereo WAV from two recordings of the same call that start at the same moment."""
    both = np.zeros((max(prison.size, visitor.size), 2), dtype="<i2")
    both[:prison.size, 0] = prison * 32767
    both[:visitor.size, 1] = visitor * 32767
    out = io.BytesIO()
    with wave.open(out, "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(SAMPLE_RATE)
        file.writeframes(both.tobytes())
    return out.getvalue()


def _open(storage_name: str) -> BinaryIO:
    path = get_settings().audio_dir / storage_name
    if not path.is_file():
        raise AudioRejected("The audio file is missing from storage.")
    return crypto.open_file(path)


def _decode(storage_name: str, channels: int) -> np.ndarray:
    data = _open(storage_name)
    audio_format = detect_format(data.read(16))
    data.seek(0)
    longest = (get_settings().max_audio_minutes * 60 + 5) * SAMPLE_RATE
    resampler = av.AudioResampler(format="s16", layout="stereo" if channels == 2 else "mono", rate=SAMPLE_RATE)
    parts, total = [], 0
    try:
        with av.open(data, format=audio_format.demuxer) as container:
            for frame in container.decode(audio=0):
                for piece in resampler.resample(frame):
                    parts.append(piece.to_ndarray().reshape(-1, channels))
                    total += len(parts[-1])
                if total > longest:
                    raise AudioRejected(
                        f"This recording is longer than {get_settings().max_audio_minutes} minutes."
                    )
            parts += [piece.to_ndarray().reshape(-1, channels) for piece in resampler.resample(None)]
    except (av.error.FFmpegError, ValueError) as error:
        raise AudioRejected("The audio could not be decoded. The file may be damaged.") from error
    samples = np.concatenate(parts) if parts else np.zeros((0, channels), dtype=np.int16)
    if len(samples) < MIN_SECONDS * SAMPLE_RATE:
        raise AudioRejected("This recording is shorter than one second.")
    return samples.astype(np.float32) / 32768.0


def waveform(
    samples: np.ndarray, points: int = WAVEFORM_POINTS, loudest: float | None = None
) -> list[float]:
    peaks = np.array([np.abs(part).max() for part in np.array_split(samples, points) if part.size])
    loudest = loudest or float(peaks.max()) or 1.0
    return [round(float(peak) / loudest, 3) for peak in peaks]
