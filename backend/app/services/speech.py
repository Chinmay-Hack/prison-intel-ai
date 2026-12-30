"""Speech recognition with Faster-Whisper, running entirely on this computer."""

import importlib.util
import logging
import math
import os
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from app.core.config import get_settings
from app.services import gpu
from app.services.audio_files import SAMPLE_RATE
from app.services.languages import written_in

logger = logging.getLogger("uvicorn.error")

LANGUAGES = {"kn": "Kannada", "en": "English", "hi": "Hindi"}
# Below this share, the speech is probably not in one of the three supported languages.
MIN_LANGUAGE_SHARE = 0.5
# In a live chunk, a silence this long between two words starts a new line.
LINE_BREAK_SECONDS = 0.6
# A stretch shorter than this, or with a smaller lead for one language, does not decide alone.
SURE_SECONDS, SURE_SHARE = 0.8, 0.6
# How much of the earlier transcript helps the model with the next chunk.
PROMPT_CHARACTERS = 200
# The model writes at most 448 tokens for one piece of audio. Kannada and Hindi letters take several
# tokens each, so half a minute of fast speech does not fit and its end would silently be missing.
LONGEST_PIECE_SECONDS = 12


UNCERTAIN = (
    "The language is uncertain and was treated as {}. If that is wrong, upload the recording again "
    "and choose the language."
)
NO_SPEECH = "No speech was found in this recording."


MEMORY_WAITS = (1.0, 3.0)  # seconds before trying again when graphics memory is full


class SpeechUnavailable(Exception):
    """The message is safe to show to an officer."""


@dataclass(frozen=True)
class SpokenLine:
    start: float
    end: float
    text: str
    translation: str | None
    clarity: float | None = None  # how sure the model was of these words, 0 to 1
    language: str | None = None
    # Each word as start, end, text. Used to cut a line where the speaker changes, then dropped.
    words: tuple[tuple[float, float, str], ...] = ()


@dataclass(frozen=True)
class Transcript:
    language: str | None
    lines: list[SpokenLine]
    model: str
    notice: str | None


@dataclass(frozen=True)
class _Loaded:
    model: object
    device: str


_lock = threading.Lock()
_loaded: _Loaded | None = None
_kannada = None


def model_folder() -> Path:
    return get_settings().models_dir / f"faster-whisper-{get_settings().whisper_model}"


def is_installed() -> bool:
    return importlib.util.find_spec("faster_whisper") is not None


def is_downloaded() -> bool:
    return (model_folder() / "model.bin").is_file()


def loaded_device() -> str | None:
    return _loaded.device if _loaded else None


def _add_gpu_libraries() -> None:
    """The NVIDIA pip packages keep their DLLs in folders that Windows does not search."""
    if sys.platform != "win32":
        return
    for package in ("nvidia.cublas", "nvidia.cudnn"):
        spec = importlib.util.find_spec(package) if importlib.util.find_spec("nvidia") else None
        for location in (spec.submodule_search_locations if spec else None) or ():
            folder = Path(location) / "bin"
            if folder.is_dir():
                os.add_dll_directory(str(folder))
                os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"


def _load() -> _Loaded:
    global _loaded
    with _lock:
        if _loaded:
            return _loaded
        if not is_installed():
            raise SpeechUnavailable("Faster-Whisper is not installed.")
        if not is_downloaded():
            raise SpeechUnavailable(
                "The speech model is not downloaded. Run: python -m app.download_model"
            )
        _add_gpu_libraries()
        from faster_whisper import WhisperModel

        wanted = get_settings().whisper_device
        # Both formats use the same model files. The smaller one leaves room on the GPU for the
        # language model.
        attempts = [("cuda", get_settings().whisper_precision), ("cpu", "int8")]
        for device, precision in [a for a in attempts if wanted in ("auto", a[0])]:
            try:
                model = WhisperModel(str(model_folder()), device=device, compute_type=precision)
                # GPU libraries load on first use, so run it once before trusting it.
                model.detect_language(np.zeros(SAMPLE_RATE, dtype=np.float32))
            except (RuntimeError, ValueError, OSError) as error:
                logger.warning("Speech model could not start on %s: %s", device, error)
                continue
            _loaded = _Loaded(model, "GPU" if device == "cuda" else "CPU")
            logger.info("Speech model %s is ready on the %s",
                        get_settings().whisper_model, _loaded.device)
            return _loaded
        raise SpeechUnavailable("The speech model could not start on this computer.")


def _kannada_model():
    """A model that knows only Kannada, if one was chosen. Otherwise None."""
    global _kannada
    name = get_settings().kannada_speech_model
    if not name:
        return None
    with _lock:
        if _kannada is None:
            folder = get_settings().models_dir / name
            if not (folder / "model.bin").is_file():
                raise SpeechUnavailable(f"The Kannada speech model {name} is not in the models folder.")
            from faster_whisper import WhisperModel

            on_gpu = _loaded and _loaded.device == "GPU"
            try:
                _kannada = WhisperModel(
                    str(folder), device="cuda" if on_gpu else "cpu",
                    compute_type=get_settings().whisper_precision if on_gpu else "int8")
            except (ValueError, OSError) as error:
                raise SpeechUnavailable("The Kannada speech model could not start.") from error
            logger.info("Kannada speech model %s is ready", folder.name)
        return _kannada


def _kannada_lines(model, samples: np.ndarray, pieces: list[float]):
    """One line for each stretch of speech. This model was trained without times, so the times are
    those of the stretch, and there are none for single words."""
    for start, end in zip(pieces[::2], pieces[1::2], strict=True):
        clip = samples[int(start * SAMPLE_RATE):int(end * SAMPLE_RATE)]
        with gpu.speech.turn():
            segments, _ = model.transcribe(
                clip, language="kn", beam_size=5, condition_on_previous_text=False,
                without_timestamps=True)
            found = list(segments)
        if text := " ".join(s.text.strip() for s in found).strip():
            clarity = sum(math.exp(s.avg_logprob) for s in found) / len(found)
            yield SpokenLine(start, end, text, None, round(clarity, 3))


def _within(samples: np.ndarray, spans: list[float]) -> list[float]:
    """The stretches of speech between pauses, inside the given spans."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    found = []
    for start, end in zip(spans[::2], spans[1::2], strict=True):
        clip = samples[int(start * SAMPLE_RATE):int(end * SAMPLE_RATE)]
        for part in get_speech_timestamps(clip, VadOptions(
            max_speech_duration_s=LONGEST_PIECE_SECONDS, speech_pad_ms=100,
            min_silence_duration_ms=int(LINE_BREAK_SECONDS * 1000),
        )):
            found += [start + part["start"] / SAMPLE_RATE, start + part["end"] / SAMPLE_RATE]
    return found


def warm_up() -> None:
    """Load the model early so the first recording does not wait for it."""
    try:
        _load()
        _kannada_model()
    except SpeechUnavailable as error:
        logger.warning("%s", error)
    except Exception:
        # Must not end the worker thread: each recording will report the problem itself.
        logger.exception("The speech model could not be loaded")


def transcribe(
    samples: np.ndarray, language: str | None, on_progress: Callable[[float], None]
) -> Transcript:
    """A whole recording."""
    return _patiently(lambda: _transcribe(samples, language, on_progress))


def transcribe_chunk(
    samples: np.ndarray, language: str | None, earlier: str, usual: str | None = None,
) -> Transcript:
    """A few seconds from the middle of a conversation, given the text just before them.

    Without that text the model often drops punctuation and runs several sentences together.
    `usual` is the language to assume where the sound alone does not settle it.
    """
    return _patiently(lambda: _transcribe(
        samples, language, lambda _: None, prompt=earlier[-PROMPT_CHARACTERS:] or None,
        break_at_pauses=True, usual=usual,
    ))


def _patiently(work: Callable[[], Transcript]) -> Transcript:
    """Other programs share the graphics card, so a lack of memory often passes. The same audio is
    tried again, and nothing is skipped."""
    for wait in (*MEMORY_WAITS, None):
        try:
            return work()
        except RuntimeError as error:
            if "out of memory" not in str(error).lower():
                raise
            logger.warning("The graphics card is out of memory. Next try in %s s", wait)
            if wait is None:
                raise SpeechUnavailable(
                    "The graphics card ran out of memory. Close other programs that use it, "
                    "then start again.") from error
            time.sleep(wait)
    raise AssertionError("unreachable")


def _clarity(words) -> float | None:
    return round(sum(word.probability for word in words) / len(words), 3) if words else None


def _timed(words) -> tuple[tuple[float, float, str], ...]:
    return tuple((word.start, word.end, word.word) for word in words or ())


def _split(segment) -> list[SpokenLine]:
    """One line for every stretch of speech without a pause."""
    groups = []
    for word in segment.words or ():
        if groups and word.start - groups[-1][-1].end < LINE_BREAK_SECONDS:
            groups[-1].append(word)
        else:
            groups.append([word])
    return [
        SpokenLine(group[0].start, group[-1].end, "".join(w.word for w in group), None,
                   _clarity(group), words=_timed(group))
        for group in groups
    ] or [segment]


def _in_turns(segments):
    """The model works while this is read. Between two pieces another call may have its turn."""
    while True:
        with gpu.speech.turn():
            segment = next(segments, None)
        if segment is None:
            return
        yield segment


def has_speech(samples: np.ndarray) -> bool:
    """Checked on the processor, so a silent side of a call costs no graphics time."""
    from faster_whisper.vad import get_speech_timestamps

    return bool(get_speech_timestamps(samples))


def _stretches(
    model, samples: np.ndarray, usual: str | None = None,
) -> list[tuple[float, float, str, bool]]:
    """Every stretch of speech as start, end, language, and whether one of the three fits well.

    People change language within a call, so each stretch between two pauses is judged alone. A
    short or doubtful one takes the language of its neighbour, or else the usual one.
    """
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    found = []
    for part in get_speech_timestamps(samples, VadOptions(
        max_speech_duration_s=LONGEST_PIECE_SECONDS, min_silence_duration_ms=300, speech_pad_ms=100,
    )):
        with gpu.speech.turn():
            _, _, every = model.detect_language(samples[part["start"]:part["end"]])
        shares = {code: share for code, share in every if code in LANGUAGES}
        best, known = max(shares, key=shares.get), sum(shares.values())
        long = part["end"] - part["start"] >= SURE_SECONDS * SAMPLE_RATE
        # With something to fall back on, a language has to win against all others, not only
        # against the other two of ours.
        clear = shares[best] >= (MIN_LANGUAGE_SHARE if usual else SURE_SHARE * known)
        found.append([part["start"] / SAMPLE_RATE, part["end"] / SAMPLE_RATE, best,
                      known >= MIN_LANGUAGE_SHARE,
                      long and clear])
    for index, stretch in enumerate(found):
        if not stretch[4]:
            sure = [(abs(other - index), found[other][2])
                    for other in range(len(found)) if found[other][4]]
            if sure:
                stretch[2] = min(sure)[1]
            elif usual:
                stretch[2:4] = usual, True
    return [tuple(stretch[:4]) for stretch in found]


def _grouped(stretches) -> list[tuple[str, list[float]]]:
    """Neighbouring stretches of one language, cut into pieces the model can finish."""
    groups: list[tuple[str, list[float]]] = []
    for start, end, code, _ in stretches:
        if not groups or groups[-1][0] != code:
            groups.append((code, [start, end]))
        elif end - groups[-1][1][-2] <= LONGEST_PIECE_SECONDS:
            groups[-1][1][-1] = end
        else:
            groups[-1][1].extend((start, end))
    return groups


def _pieces(samples: np.ndarray) -> list[float]:
    """Where to cut, as start, end, start, end: at pauses, and never longer than the limit."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    pieces: list[list[float]] = []
    for speech in get_speech_timestamps(samples, VadOptions(
        max_speech_duration_s=LONGEST_PIECE_SECONDS, min_silence_duration_ms=300,
    )):
        start, end = speech["start"] / SAMPLE_RATE, speech["end"] / SAMPLE_RATE
        if pieces and end - pieces[-1][0] <= LONGEST_PIECE_SECONDS:
            pieces[-1][1] = end
        else:
            pieces.append([start, end])
    return [second for piece in pieces for second in piece]


def _transcribe(
    samples: np.ndarray, language: str | None, on_progress: Callable[[float], None],
    prompt: str | None = None, break_at_pauses: bool = False, usual: str | None = None,
) -> Transcript:
    loaded = _load()
    model, notice = loaded.model, None
    duration = samples.size / SAMPLE_RATE

    parts: list[tuple[str, dict]] = []
    if language is None:
        stretches = _stretches(model, samples, usual) if usual else _stretches(model, samples)
        groups = _grouped(stretches)
        if stretches and not any(fits for *_, fits in stretches):
            notice = UNCERTAIN.format(LANGUAGES[groups[0][0]])
        if len(groups) > 1:
            parts = [(code, {"clip_timestamps": pieces}) for code, pieces in groups]
        elif groups:
            language = groups[0][0]
    if language is not None:
        how: dict = {"vad_filter": True}
        if language != "en" and (pieces := _pieces(samples)):
            how = {"clip_timestamps": pieces}
        parts = [(language, how)]

    lines: list[SpokenLine] = []
    kannada = _kannada_model() if any(code == "kn" for code, _ in parts) else None
    for code, how in parts:
        if code == "kn" and kannada:
            spans = _within(samples, how.get("clip_timestamps") or [0.0, duration])
            for line in _kannada_lines(kannada, samples, spans):
                lines.append(replace(
                    line, start=round(line.start, 2), end=round(min(duration, line.end), 2),
                    translation=_translate(model, samples, line, code), language=code))
                on_progress(min(1.0, line.end / duration))
            continue
        needs_english = code != "en"
        # The text before a change of language would pull the model back to the old language.
        fitting = prompt if prompt and (len(parts) == 1 or code in written_in(prompt)[:1]) else None
        with gpu.speech.turn():
            segments, _ = model.transcribe(
                samples, language=code, beam_size=5, **how,
                condition_on_previous_text=False, word_timestamps=True, initial_prompt=fitting,
            )
        for segment in _in_turns(segments):
            split = break_at_pauses or needs_english or len(parts) > 1
            for part in _split(segment) if split else [segment]:
                if text := part.text.strip():
                    whole = isinstance(part, SpokenLine)
                    lines.append(SpokenLine(
                        start=round(max(0.0, part.start), 2),
                        end=round(min(duration, max(part.start, part.end)), 2),
                        text=text,
                        translation=(
                            _translate(model, samples, part, code) if needs_english else None
                        ),
                        clarity=part.clarity if whole else _clarity(part.words),
                        language=code,
                        words=part.words if whole else _timed(part.words),
                    ))
            on_progress(min(1.0, segment.end / duration))

    if lines:
        spoken: dict[str, float] = {}
        for line in lines:
            spoken[line.language] = spoken.get(line.language, 0) + line.end - line.start
        language = max(spoken, key=spoken.get)
    else:
        language, notice = None, NO_SPEECH
    name = f"Whisper {get_settings().whisper_model} on {loaded.device}"
    if kannada:
        name += f", Kannada by {Path(get_settings().kannada_speech_model).name}"
    return Transcript(language, lines, name, notice)


def _translate(model, samples: np.ndarray, segment, language: str) -> str | None:
    """Translate one line at a time, so each English line stays beside its original."""
    clip = samples[int(segment.start * SAMPLE_RATE):int(segment.end * SAMPLE_RATE) + 1]
    if clip.size < SAMPLE_RATE // 5:
        return None
    with gpu.speech.turn():
        parts, _ = model.transcribe(
            clip, language=language, task="translate", beam_size=5,
            condition_on_previous_text=False, without_timestamps=True,
        )
        return " ".join(part.text.strip() for part in parts).strip() or None
