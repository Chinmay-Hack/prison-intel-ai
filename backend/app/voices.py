"""Offline Kannada and Hindi computer voices, for fictional demo and test audio only.

They are Meta's MMS voices (CC BY-NC 4.0, so not for commercial use) converted to ONNX, from
huggingface.co/willwade/mms-tts-multilingual-models-onnx. Files: storage/models/voices/<kan|hin>/
model.onnx and tokens.txt. The app itself never uses them.
"""

import re
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.core.config import get_settings

RATE = 16_000


def folder(language: str) -> Path:
    return get_settings().models_dir / "voices" / language


def is_available(language: str) -> bool:
    return (folder(language) / "model.onnx").is_file()


@lru_cache
def _load(language: str):
    import onnxruntime

    tokens = {}
    for line in (folder(language) / "tokens.txt").read_text(encoding="utf-8").splitlines():
        symbol, _, number = line.rpartition(" ")
        tokens[symbol or " "] = int(number)
    model = onnxruntime.InferenceSession(
        str(folder(language) / "model.onnx"), providers=["CPUExecutionProvider"])
    return model, tokens


def speak(language: str, text: str, pitch: float = 1.0) -> np.ndarray:
    """16 kHz samples between -1 and 1. A pitch above 1 sounds higher."""
    model, tokens = _load(language)
    text = re.sub(r"[।.,?!]+", " ", text.lower()).strip()
    unknown = {c for c in text if c not in tokens}
    if unknown:
        raise ValueError(f"The {language} voice cannot say: {sorted(unknown)}")
    ids = [0]
    for character in text:  # the voice expects a blank between all characters
        ids += [tokens[character], 0]
    given = {
        "x": np.array([ids], dtype=np.int64), "x_length": np.array([len(ids)], dtype=np.int64),
        "noise_scale": np.array([0.667], dtype=np.float32),
        "length_scale": np.array([pitch], dtype=np.float32),
        "noise_scale_w": np.array([0.8], dtype=np.float32),
    }
    names = {item.name for item in model.get_inputs()}
    sound = model.run(None, {key: value for key, value in given.items() if key in names})[0]
    sound = np.asarray(sound, dtype=np.float32).reshape(-1)
    places = np.arange(0, sound.size - 1, pitch)
    sound = np.interp(places, np.arange(sound.size), sound)
    return (0.8 * sound / (np.abs(sound).max() or 1)).astype(np.float32)


def write(path: Path, sound: np.ndarray) -> None:
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes((sound * 32767).astype("<i2").tobytes())
