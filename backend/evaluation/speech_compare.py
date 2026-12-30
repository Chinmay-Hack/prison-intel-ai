"""Compare speech models on exactly the same Kannada and mixed-language audio.

    python -m evaluation.speech_compare prepare WORK FLEURS_FOLDER   (once)
    python -m evaluation.speech_compare run WORK NAME MODEL_FOLDER [--plain] [--by-piece] [--clean]
    python -m evaluation.speech_compare run WORK NAME MODEL_FOLDER --speed   (nothing else running)
    python -m evaluation.speech_compare show WORK

Human speech: Google FLEURS, Kannada (CC BY 4.0), read aloud. The clips are chosen by a fixed random
seed before any model has heard them. Each is tested as it is, in telephone quality, and in
telephone quality with noise. Mixed speech: computer voices, see dataset/mixed_speech.txt.
"""

import csv
import io
import json
import random
import re
import subprocess
import sys
import tarfile
import tempfile
import time
import unicodedata
import wave
from pathlib import Path

import av
import numpy as np

from evaluation.speech_run import errors

RATE = 16_000
CLIPS = 60
LANGUAGES = ("kn", "en", "hi")
MIXED = Path(__file__).parent / "dataset" / "mixed_speech.txt"


def words(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", text.lower()).replace("\u200c", "").replace("\u200d", "")
    return re.sub(r"[^\w\s\u0900-\u0963\u0966-\u0dff]", " ", text).split()


def script(text: str) -> str | None:
    counts = {
        "kn": len(re.findall(r"[\u0c80-\u0cff]", text)),
        "hi": len(re.findall(r"[\u0900-\u097f]", text)), "en": len(re.findall(r"[A-Za-z]", text)),
    }
    best = max(counts, key=counts.get)
    return best if counts[best] else None


def telephone(sound: np.ndarray) -> np.ndarray:
    """What a phone line leaves: 300 to 3400 Hz, 8 kHz, 8-bit mu-law."""
    spectrum = np.fft.rfft(sound)
    pitch = np.fft.rfftfreq(sound.size, 1 / RATE)
    spectrum[(pitch < 300) | (pitch > 3400)] = 0
    narrow = np.fft.irfft(spectrum, sound.size)[::2]
    narrow = narrow / (np.abs(narrow).max() or 1) * 0.9
    coded = np.round(np.sign(narrow) * np.log1p(255 * np.abs(narrow)) / np.log(256) * 127) / 127
    plain = np.sign(coded) * (256 ** np.abs(coded) - 1) / 255
    return np.interp(np.arange(sound.size) / 2, np.arange(plain.size), plain).astype(np.float32)


def noisy(sound: np.ndarray, seed: int, decibels: float = 10) -> np.ndarray:
    """Low, uneven background noise at a fixed distance below the speech."""
    noise = np.cumsum(np.random.default_rng(seed).normal(size=sound.size))
    noise = noise - np.convolve(noise, np.ones(400) / 400, "same")
    noise += np.random.default_rng(seed + 1).normal(size=sound.size) * noise.std() * 0.5
    level = np.sqrt((sound ** 2).mean() / (noise ** 2).mean()) / 10 ** (decibels / 20)
    return (sound + noise * level).astype(np.float32)


def read(data) -> np.ndarray:
    resampler = av.AudioResampler(format="s16", layout="mono", rate=RATE)
    with av.open(data) as file:
        parts = [p.to_ndarray().reshape(-1) for frame in file.decode(audio=0)
                 for p in resampler.resample(frame)]
    return np.concatenate(parts).astype(np.float32) / 32768


def mixed_items() -> list[dict]:
    items = []
    for line in MIXED.read_text(encoding="utf-8").splitlines():
        if line.startswith("=="):
            key, condition, gap = (part.strip() for part in line[2:].split("|"))
            items.append({"id": key, "condition": condition, "gap": float(gap), "parts": []})
        elif line and not line.startswith("#"):
            language, _, text = line.partition(": ")
            items[-1]["parts"].append([language, text.strip()])
    return items


def prepare(work: Path, fleurs: Path) -> None:
    from app import voices
    from app.make_demo_audio import SPEAK

    work.mkdir(parents=True, exist_ok=True)
    rows = {}
    with open(fleurs / "dev.tsv", encoding="utf-8") as file:
        for row in csv.reader(file, delimiter="\t", quoting=csv.QUOTE_NONE):
            rows[row[1]] = row
    chosen = set(random.Random(7).sample(sorted(rows), CLIPS))
    items, sounds = [], {}
    with tarfile.open(fleurs / "dev.tar.gz") as archive:
        for member in archive:  # read in memory, never unpacked to disk
            name = Path(member.name).name
            if member.isfile() and name in chosen:
                sound = read(io.BytesIO(archive.extractfile(member).read()))
                for index, (condition, version) in enumerate((
                    ("clean", sound), ("telephone", telephone(sound)),
                    ("telephone+noise", noisy(telephone(sound), len(items))),
                )):
                    key = f"{name[:-4]}-{index}"
                    sounds[key] = version
                    items.append({"id": key, "set": "human", "condition": condition,
                                  "parts": [["kn", rows[name][3], 0, sound.size / RATE]]})
    with tempfile.TemporaryDirectory() as folder:
        jobs = [{"voice": "Microsoft David Desktop", "text": text,
                 "path": str(Path(folder) / f"{item['id']}-{n}.wav")}
                for item in mixed_items() for n, (language, text) in enumerate(item["parts"])
                if language == "en"]
        (Path(folder) / "jobs.json").write_text(json.dumps(jobs), encoding="utf-8")
        (Path(folder) / "speak.ps1").write_text(SPEAK, encoding="utf-8")
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(Path(folder) / "speak.ps1"), "-Jobs", str(Path(folder) / "jobs.json")],
                       check=True)
        for item in mixed_items():
            sound, parts = [np.zeros(RATE // 2, np.float32)], []
            for n, (language, text) in enumerate(item["parts"]):
                if language == "en":
                    spoken = read(str(Path(folder) / f"{item['id']}-{n}.wav"))
                    loud = np.nonzero(np.abs(spoken) > 0.01)[0]
                    spoken = spoken[loud[0]:loud[-1]]
                else:
                    spoken = voices.speak({"kn": "kan", "hi": "hin"}[language], text, 0.92)
                start = sum(s.size for s in sound) / RATE
                parts.append([language, text, start, start + spoken.size / RATE])
                sound += [spoken, np.zeros(int(item["gap"] * RATE), np.float32)]
            sounds[item["id"]] = telephone(np.concatenate([*sound, np.zeros(RATE // 2, np.float32)]))
            items.append({"id": item["id"], "set": "mixed", "condition": item["condition"],
                          "gap": item["gap"], "parts": parts})
    np.savez(work / "sounds.npz", **sounds)
    (work / "items.json").write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    print(len(items), "samples,", round(sum(s.size for s in sounds.values()) / RATE / 60, 1), "min")


def card_memory() -> int:
    return int(subprocess.run(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        capture_output=True, text=True, check=True).stdout.split()[0])


def chosen(work: Path, speed: bool, clean: bool) -> list[dict]:
    items = json.loads((work / "items.json").read_text(encoding="utf-8"))
    if speed:  # the same 24 samples for every model
        return items[:18] + [i for i in items if i["set"] == "mixed"][:6]
    return [i for i in items if not clean or i["condition"] == "clean" or i["set"] == "mixed"]


def run(work: Path, name: str, folder: str, plain: bool, by_piece: bool, speed=False,
        clean=False) -> None:
    """Accuracy runs may share the computer. Time and memory only count from a --speed run."""
    from app.services import speech

    speech._add_gpu_libraries()
    from faster_whisper import WhisperModel

    before = card_memory()
    model = WhisperModel(folder, device="cuda", compute_type="int8_float16")
    sounds = np.load(work / "sounds.npz")
    target, peak = work / f"{'speed' if speed else 'heard'}-{name}.json", 0
    part = target.with_suffix(".part")  # a run that is stopped goes on from here
    out = [json.loads(line) for line in part.read_text(encoding="utf-8").splitlines()] \
        if part.is_file() and not speed else []
    done = {item["id"] for item in out}
    list(model.transcribe(np.zeros(RATE, np.float32), language="kn")[0])
    for item in chosen(work, speed, clean):
        if item["id"] in done:
            continue
        samples, began, lines = sounds[item["id"]], time.perf_counter(), []
        cuts = speech._pieces(samples) or [0, samples.size / RATE]
        if by_piece:  # name the language of each stretch of speech on its own
            cuts = small_pieces(samples)
        for start, end in zip(cuts[::2], cuts[1::2], strict=True):
            clip, language = samples[int(start * RATE):int(end * RATE)], "kn"
            if by_piece:
                shares = dict(model.detect_language(clip)[2])
                language = max(LANGUAGES, key=lambda code: shares.get(code, 0))
            segments, _ = model.transcribe(
                clip, language=language, beam_size=5, condition_on_previous_text=False,
                word_timestamps=not plain, without_timestamps=plain)
            lines += [[language, round(start + s.start, 2), round(start + s.end, 2), s.text.strip()]
                      for s in segments]
        out.append({"id": item["id"], "seconds": time.perf_counter() - began, "lines": lines})
        if not speed:
            with part.open("a", encoding="utf-8") as file:
                file.write(json.dumps(out[-1], ensure_ascii=False) + "\n")
        peak = max(peak, card_memory()) if len(out) % 5 == 0 else peak
    target.write_text(json.dumps({
        "name": name, "memory_mb": peak - before, "items": out}, ensure_ascii=False),
        encoding="utf-8")
    part.unlink(missing_ok=True)


def small_pieces(samples: np.ndarray) -> list[float]:
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    found = get_speech_timestamps(samples, VadOptions(
        max_speech_duration_s=12, min_silence_duration_ms=300, speech_pad_ms=100))
    return [s[key] / RATE for s in found for key in ("start", "end")] or [0, samples.size / RATE]


def show(work: Path) -> None:
    items = {i["id"]: i for i in json.loads((work / "items.json").read_text(encoding="utf-8"))}
    summary = {}
    for path in sorted(work.glob("heard-*.json")):
        heard, totals = json.loads(path.read_text(encoding="utf-8")), {}
        for result in heard["items"]:
            item = items[result["id"]]
            said = words(" ".join(part[1] for part in item["parts"]))
            got = words(" ".join(line[3] for line in result["lines"]))
            total = totals.setdefault(f"{item['set']}: {item['condition']}", [0] * 7)
            for index, value in enumerate((
                errors(said, got), len(said), errors("".join(said), "".join(got)),
                len("".join(said)), 1,
            )):
                total[index] += value
            if len({part[0] for part in item["parts"]}) > 1:  # is each part in its own script?
                for language, _, start, end in item["parts"]:
                    text = " ".join(line[3] for line in result["lines"]
                                    if min(end, line[2]) - max(start, line[1]) > (end - start) / 2)
                    total[5] += script(text) == language
                    total[6] += 1
        timed = work / f"speed-{heard['name']}.json"
        memory = pace = None
        if timed.is_file():
            quiet = json.loads(timed.read_text(encoding="utf-8"))
            length = sum(max(p[3] for p in items[r["id"]]["parts"]) for r in quiet["items"])
            memory = quiet["memory_mb"]
            pace = round(sum(r["seconds"] for r in quiet["items"]) / length * 60, 1)
        summary[heard["name"]] = {
            "memory_mb": memory, "seconds_per_audio_minute": pace,
            "conditions": {key: {
                "samples": t[4], "word_error_rate": round(t[0] / t[1], 3),
                "character_error_rate": round(t[2] / t[3], 3),
                "right_language_parts": [t[5], t[6]] if t[6] else None,
            } for key, t in totals.items()},
        }
        print(f"\n{heard['name']}: +{memory} MB, {pace} s per minute of audio")
        for key, t in totals.items():
            print(f"  {key:24} WER {t[0] / t[1]:5.1%}  CER {t[2] / t[3]:5.1%}"
                  + (f"  parts in their own language {t[5]}/{t[6]}" if t[6] else ""))
    (Path(__file__).parent / "results" / "speech-compare.json").write_text(
        json.dumps(summary, indent=1), encoding="utf-8")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    command, folder = sys.argv[1], Path(sys.argv[2])
    if command == "prepare":
        prepare(folder, Path(sys.argv[3]))
    elif command == "run":
        run(folder, sys.argv[3], sys.argv[4], "--plain" in sys.argv, "--by-piece" in sys.argv,
            "--speed" in sys.argv, "--clean" in sys.argv)
    else:
        show(folder)
