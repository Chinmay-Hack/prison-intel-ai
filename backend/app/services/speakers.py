"""Tell the two voices of a mixed recording apart, within one call and nowhere else.

This only estimates "the same voice as before" or "the other voice". It never says who somebody
is or which end of the line they are on, and nothing about a voice is stored: the measurements
live in memory with the call and disappear with it. When the estimate is weak the answer is
UNKNOWN.

Models (ONNX, on the processor, so they take no graphics memory): pyannote segmentation 3.0 finds
who speaks when in a stretch of audio, and a WeSpeaker ResNet34 compares the stretches.
"""

import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from app.core.config import get_settings
from app.models import Side

logger = logging.getLogger("uvicorn.error")

RATE = 16_000
WINDOW_SECONDS = 30.0  # how much of the call is looked at together
MIN_VOICE_SECONDS = 1.0  # less speech than this does not describe a voice
SPLIT_THRESHOLD = 0.6  # how different two stretches must be to count as two voices in a window
SAME_VOICE = 0.45  # likeness at which a stretch belongs to a voice heard before
NEW_VOICE = 0.35  # below this it is a different voice
MAIN_SHARE = 0.65  # a line belongs to a voice that speaks at least this share of it
SIDES = (Side.SPEAKER_1, Side.SPEAKER_2)

_lock = threading.Lock()
_tools = None


def folder() -> Path:
    return get_settings().models_dir / "speakers"


def is_available() -> bool:
    return get_settings().speaker_separation and all(
        (folder() / f"{name}.onnx").is_file() for name in ("segmentation", "embedding"))


def _load():
    global _tools
    with _lock:
        if _tools is None:
            import sherpa_onnx as sherpa

            embedding = sherpa.SpeakerEmbeddingExtractorConfig(
                model=str(folder() / "embedding.onnx"), num_threads=2)
            _tools = (
                sherpa.OfflineSpeakerDiarization(sherpa.OfflineSpeakerDiarizationConfig(
                    segmentation=sherpa.OfflineSpeakerSegmentationModelConfig(
                        pyannote=sherpa.OfflineSpeakerSegmentationPyannoteModelConfig(
                            model=str(folder() / "segmentation.onnx")), num_threads=2),
                    embedding=embedding,
                    clustering=sherpa.FastClusteringConfig(
                        num_clusters=-1, threshold=SPLIT_THRESHOLD),
                    min_duration_on=0.2, min_duration_off=0.3,
                )),
                sherpa.SpeakerEmbeddingExtractor(embedding),
            )
        return _tools


@dataclass(frozen=True)
class Turn:
    start: float
    end: float
    side: Side


@dataclass
class _Voice:
    side: Side
    total: np.ndarray
    seconds: float

    def likeness(self, other: np.ndarray) -> float:
        return float(self.total @ other / (np.linalg.norm(self.total) or 1))


@dataclass
class Separator:
    """The voices of one call, numbered in the order they were first heard."""

    voices: list[_Voice] = field(default_factory=list)
    learned_to: float = 0.0  # audio before this has already shaped the voices

    def turns(self, samples: np.ndarray, end: float) -> list[Turn]:
        """Who speaks when in the last stretch of the audio heard up to `end`."""
        start = max(0.0, end - WINDOW_SECONDS)
        clip = samples[int(start * RATE):int(end * RATE)]
        diarize, extractor = _load()
        with _lock:  # the tools are shared by all calls
            found = diarize.process(clip).sort_by_start_time()
            groups: dict[int, list] = {}
            for piece in found:
                groups.setdefault(piece.speaker, []).append(piece)
            prints = {}
            for speaker, pieces in groups.items():
                sound = np.concatenate([
                    clip[int(p.start * RATE):int(p.end * RATE)] for p in pieces])
                if sound.size >= MIN_VOICE_SECONDS * RATE:
                    stream = extractor.create_stream()
                    stream.accept_waveform(RATE, sound)
                    stream.input_finished()
                    vector = np.asarray(extractor.compute(stream))
                    prints[speaker] = (vector / (np.linalg.norm(vector) or 1), sound.size / RATE)
        sides = self._match(prints)
        self.learned_to = end
        return [Turn(start + p.start, start + p.end, sides.get(p.speaker, Side.UNKNOWN))
                for p in found]

    def _match(self, prints: dict[int, tuple[np.ndarray, float]]) -> dict[int, Side]:
        sides = {}
        # The voice with the most speech is the most certain, so it chooses first.
        for speaker, (vector, seconds) in sorted(
                prints.items(), key=lambda item: -item[1][1]):
            scores = sorted(((v.likeness(vector), v) for v in self.voices),
                            key=lambda pair: -pair[0])
            if scores and scores[0][0] >= SAME_VOICE:
                voice = scores[0][1]
                voice.total = voice.total + vector * seconds
                voice.seconds += seconds
            elif len(self.voices) < len(SIDES) and (not scores or scores[0][0] < NEW_VOICE):
                voice = _Voice(SIDES[len(self.voices)], vector * seconds, seconds)
                self.voices.append(voice)
            else:
                continue  # a third voice, or too close to call
            sides[speaker] = voice.side
        # While only one voice was found, either one person spoke or the sound is too poor to tell
        # two apart. Naming it would be a guess: on noisy telephone audio that guess was wrong for
        # four lines in ten.
        return sides if len(self.voices) == len(SIDES) else {}


def side_of(start: float, end: float, turns: list[Turn]) -> Side:
    """The one voice that clearly speaks here, or UNKNOWN when nobody or both do."""
    shares: dict[Side, float] = {}
    for turn in turns:
        shared = min(end, turn.end) - max(start, turn.start)
        if shared > 0:
            shares[turn.side] = shares.get(turn.side, 0.0) + shared
    if not shares:
        return Side.UNKNOWN
    side = max(shares, key=shares.get)
    return side if shares[side] / sum(shares.values()) >= MAIN_SHARE else Side.UNKNOWN
