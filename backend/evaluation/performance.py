"""Measure speed, memory and transcription errors of the real system on this computer.

    python -m evaluation.performance

Uses only the fictional scenario recordings, spoken by a computer voice. Stop the backend first:
it keeps its own copy of the speech model on the GPU, which would spoil the memory figures.
"""

import json
import re
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from app.core.config import get_settings
from app.scenarios import SCENARIOS
from app.services import analysis, live, speech
from app.services.analysis import ollama

SAMPLE_RATE = 16_000
NUMBERS = dict(zip("0 1 2 3 4 5 6 7 8 9 10".split(),
                   "zero one two three four five six seven eight nine ten".split(), strict=True))


class Watch(threading.Thread):
    """Highest GPU memory, GPU load and system memory while something runs."""

    def __init__(self):
        super().__init__(daemon=True)
        self.samples, self.done = [], threading.Event()

    def run(self):
        while not self.done.wait(0.4):
            self.samples.append(gpu())

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *_):
        self.done.set()
        self.join()
        self.samples.append(gpu())

    @property
    def peak(self) -> dict:
        return {"gpu_memory_mb": max(s[0] for s in self.samples),
                "gpu_load_percent": max(s[1] for s in self.samples),
                "ram_used_gb": round(max(s[2] for s in self.samples), 1)}


def gpu() -> tuple[int, int, float]:
    used, load = subprocess.run(
        ["nvidia-smi", "--query-gpu=memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
        capture_output=True, text=True, check=True).stdout.split(",")
    return int(used), int(load), ram_used_gb()


def ram_used_gb() -> float:
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong) for name in
            ("total", "free", "page_total", "page_free", "virtual", "virtual_free", "extended")]

    status = Status()
    status.length = ctypes.sizeof(Status)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return (status.total - status.free) / 1024**3


def words(text: str) -> list[str]:
    return [NUMBERS.get(w, w) for w in re.findall(r"[\w']+", text.casefold().replace("’", "'"))]


def word_errors(reference: str, heard: str) -> tuple[int, int]:
    """Fewest changed, missing and added words, and the length of the reference."""
    a, b = words(reference), words(heard)
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        before, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (x != y))
    return row[-1], len(a)


def samples_of(path: Path) -> np.ndarray:
    import av

    with av.open(str(path)) as container:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
        parts = [p.to_ndarray().reshape(-1) for f in container.decode(audio=0)
                 for p in resampler.resample(f)]
    return np.concatenate(parts).astype(np.float32) / 32768


def to_lines(transcript) -> list[analysis.Line]:
    return [analysis.Line(i, s.start, s.end, s.text, s.translation)
            for i, s in enumerate(transcript.lines)]


def main() -> int:
    # Unload the language model first, so that loading it is really measured.
    ollama._call("POST", "/api/generate", 30, {"model": get_settings().ollama_model, "keep_alive": 0})
    for _ in range(60):  # unloading happens in the background
        if ollama.memory() is None:
            break
        time.sleep(0.5)
    time.sleep(1)
    report = {"date": datetime.now(UTC).isoformat(timespec="seconds"),
              "model": get_settings().ollama_model, "before": gpu()[0]}
    began = time.perf_counter()
    speech.warm_up()
    report["speech_load_seconds"] = round(time.perf_counter() - began, 1)
    report["gpu_with_speech_mb"] = gpu()[0]

    began = time.perf_counter()
    ollama.check()
    report["ai_load_seconds"] = round(time.perf_counter() - began, 1)
    report["gpu_with_both_mb"] = gpu()[0]
    report["ai_memory"] = ollama.memory()

    audio = {s.key: samples_of(live.scenario_path(s)) for s in SCENARIOS}
    errors = total = 0
    report["word_errors"] = {}
    for scenario in SCENARIOS:
        heard = speech.transcribe(audio[scenario.key], "en", lambda _: None)
        wrong, count = word_errors(" ".join(text for _, text in scenario.lines),
                                   " ".join(line.text for line in heard.lines))
        report["word_errors"][scenario.key] = [wrong, count]
        errors, total = errors + wrong, total + count
    report["word_error_rate"] = round(errors / total, 3)

    order = np.concatenate([np.concatenate([audio[k], np.zeros(SAMPLE_RATE, np.float32)]) for k in "BDAC"])
    report["lengths"] = []
    for seconds in (30, 60, 300):
        clip = np.tile(order, 1 + seconds * SAMPLE_RATE // order.size)[:seconds * SAMPLE_RATE]
        with Watch() as watch:
            began = time.perf_counter()
            transcript = speech.transcribe(clip, "en", lambda _: None)
            heard = time.perf_counter()
            outcome = analysis.analyze(to_lines(transcript), "en")
        report["lengths"].append({
            "audio_seconds": seconds, "lines": len(transcript.lines),
            "transcription_seconds": round(heard - began, 1),
            "analysis_seconds": round(outcome.seconds, 1), "status": outcome.status,
            "parts": outcome.details.get("parts"), "alerts": len(outcome.result.findings),
            **watch.peak,
        })
        print(report["lengths"][-1], flush=True)

    folder = Path(__file__).parent / "results"
    folder.mkdir(exist_ok=True)
    name = f"performance--{report['model'].replace(':', '-')}.json"
    (folder / name).write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "lengths"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
