"""How well the app's own speech recognition writes down read Kannada.

    python -m evaluation.slr126_run [--limit 200]        (nothing else on the graphics card)

Audio and reference texts: a small part of the test set of the IISc-MILE Kannada ASR Corpus,
https://openslr.org/126/ (CC BY 2.0), see datasets/kannada/openslr_slr126_sample/README.md.
The model runs with the settings of the app and is not changed. Only the English translation is left
out, because it has no effect on the Kannada text.
"""

import argparse
import json
import random
import statistics
import time
import unicodedata
import wave
from collections import Counter
from pathlib import Path

import numpy as np

from app.core.config import BACKEND_DIR
from app.services import speech
from evaluation.speech_compare import noisy, script, telephone, words
from evaluation.speech_run import errors

SAMPLE = BACKEND_DIR.parent / "datasets" / "kannada" / "openslr_slr126_sample"
RESULT = Path(__file__).parent / "results" / "slr126.json"
HARD = 40  # clips that are also heard in the other ways. Some clips take the model most of a minute


def read(path: Path) -> np.ndarray:
    with wave.open(str(path)) as file:
        assert (file.getframerate(), file.getnchannels(), file.getsampwidth()) == (16000, 1, 2)
        return np.frombuffer(file.readframes(file.getnframes()), "<i2").astype(np.float32) / 32768


def changes(wanted: list[str], heard: list[str]) -> list[tuple[str, str]]:
    """The word pairs of the shortest edit: (said, "") was missed and ("", heard) was added."""
    rows = [[(i + j, None) if not i or not j else (0, None) for j in range(len(heard) + 1)]
            for i in range(len(wanted) + 1)]
    for i in range(1, len(wanted) + 1):
        for j in range(1, len(heard) + 1):
            rows[i][j] = min((rows[i - 1][j - 1][0] + (wanted[i - 1] != heard[j - 1]), 0),
                             (rows[i - 1][j][0] + 1, 1), (rows[i][j - 1][0] + 1, 2))
    i, j, found = len(wanted), len(heard), []
    while i or j:
        step = rows[i][j][1] if i and j else (1 if i else 2)
        if step == 0:
            i, j = i - 1, j - 1
            if wanted[i] != heard[j]:
                found.append((wanted[i], heard[j]))
        elif step == 1:
            i -= 1
            found.append((wanted[i], ""))
        else:
            j -= 1
            found.append(("", heard[j]))
    return found[::-1]


def listen(key: str, sound: np.ndarray, wanted: str, language: str | None) -> dict:
    began = time.perf_counter()
    result = speech.transcribe(sound, language, lambda _: None)
    took = time.perf_counter() - began
    said, heard = words(wanted), words(" ".join(line.text for line in result.lines))
    seconds = sound.size / 16000
    times = [(line.start, line.end) for line in result.lines]
    return {
        "id": key, "seconds": round(seconds, 2), "took": round(took, 2),
        "language": result.language, "script": script(" ".join(heard)),
        "said": " ".join(said), "heard": " ".join(heard),
        "words": len(said), "word_errors": errors(said, heard),
        "characters": len("".join(said)),
        "character_errors": errors("".join(said), "".join(heard)),
        "changes": changes(said, heard), "lines": times,
        "times_ok": all(0 <= a < b <= seconds + 0.01 for a, b in times)
        and all(a[1] <= b[0] + 0.05 for a, b in zip(times, times[1:], strict=False)),
    }


def summary(rows: list[dict]) -> dict:
    total = lambda name: sum(row[name] for row in rows)  # noqa: E731
    rates = [row["word_errors"] / row["words"] for row in rows]
    rng, spread = random.Random(1), []
    for _ in range(1000):
        some = rng.choices(rows, k=len(rows))
        spread.append(sum(r["word_errors"] for r in some) / sum(r["words"] for r in some))
    spread.sort()
    kinds = Counter("missed" if not b else "added" if not a else "changed"
                    for row in rows for a, b in row["changes"])
    return {
        "clips": len(rows), "minutes": round(total("seconds") / 60, 1), "words": total("words"),
        "wer": round(total("word_errors") / total("words"), 4),
        "wer_95_percent": [round(spread[25], 4), round(spread[974], 4)],
        "cer": round(total("character_errors") / total("characters"), 4),
        "median_clip_wer": round(statistics.median(rates), 4),
        "clips_without_error": sum(rate == 0 for rate in rates),
        "word_changes": dict(kinds),
        "heard_as": dict(Counter(row["language"] or "nothing" for row in rows)),
        "written_in": dict(Counter(row["script"] or "nothing" for row in rows)),
        "empty": sum(not row["heard"] for row in rows),
        "times_in_order": sum(row["times_ok"] for row in rows),
        "times_faster_than_speech": round(total("seconds") / total("took"), 1),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=200)
    limit = parser.parse_args().limit
    paths = sorted((SAMPLE / "audio").glob("*.wav"))
    pairs = [(p.stem, read(p), (SAMPLE / "transcripts" / f"{p.stem}.txt").read_text("utf-8-sig"))
             for p in random.Random(7).sample(paths, min(limit, len(paths)))]
    speech._translate = lambda *_: None
    speech.warm_up()
    sets = {
        "automatic": (pairs, lambda s, n: s, None),
        "kannada_chosen": (pairs[:HARD], lambda s, n: s, "kn"),
        "telephone": (pairs[:HARD], lambda s, n: telephone(s), None),
        "telephone_noise": (pairs[:HARD], lambda s, n: noisy(telephone(s), n), None),
    }
    out = {"model": speech.model_folder().name, "device": speech.loaded_device(), "results": {}}
    if RESULT.exists():  # an interrupted run goes on where it stopped. Delete the file to start anew
        out = json.loads(RESULT.read_text("utf-8"))
    for name, (some, change, language) in sets.items():
        if name in out["results"]:
            continue
        rows = [listen(key, change(sound, n), unicodedata.normalize("NFC", text), language)
                for n, (key, sound, text) in enumerate(some)]
        out["results"][name] = summary(rows) | {"clip_results": rows}
        print(name, json.dumps(summary(rows), ensure_ascii=False), flush=True)
        first = out["results"]["automatic"]["clip_results"][:HARD]
        out["same_clips_automatic"] = summary(first)  # to compare the other ways with
        RESULT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")


if __name__ == "__main__":
    main()
