"""How well the speech model hears Kannada, Hindi and English, on computer-made voices.

    python -m evaluation.speech_run

The voices are synthetic, one per language, reading fictional calls. Real telephone calls with
noise, dialects and overlapping people are harder, so these figures are an upper limit.
"""

import json
import re
import wave
from pathlib import Path

import numpy as np

from app.scenarios import SCENARIOS
from app.services import speech
from app.services.live import scenario_path


def words(text: str) -> list[str]:
    return re.sub(r"[^\w\s\u0900-\u0dff]", " ", text.lower().replace("।", " ")).split()


def errors(wanted, heard) -> int:
    """Insertions, deletions and replacements."""
    row = list(range(len(heard) + 1))
    for i, a in enumerate(wanted, 1):
        before, row[0] = row[0], i
        for j, b in enumerate(heard, 1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (a != b))
    return row[-1]


def main() -> None:
    totals: dict[str, list[int]] = {}
    calls = []
    for scenario in SCENARIOS:
        with wave.open(str(scenario_path(scenario)), "rb") as file:
            rate = file.getframerate()
            samples = np.frombuffer(file.readframes(file.getnframes()), "<i2") / 32768
        if rate != 16_000:
            samples = np.interp(np.arange(0, samples.size, rate / 16_000),
                                np.arange(samples.size), samples)
        heard = speech.transcribe(samples.astype(np.float32), None, lambda _: None)
        said, got = (" ".join(x) for x in (
            (text for _, text in scenario.lines), (line.text for line in heard.lines)))
        w, c = errors(words(said), words(got)), errors("".join(words(said)), "".join(words(got)))
        total = totals.setdefault(scenario.language, [0, 0, 0, 0])
        for i, n in enumerate((w, len(words(said)), c, len("".join(words(said))))):
            total[i] += n
        calls.append({"scenario": scenario.key, "spoken": scenario.language,
                      "detected": heard.language})
        print(f"{scenario.key} spoken={scenario.language} detected={heard.language} "
              f"word errors={w / len(words(said)):.0%} character errors={c / len(''.join(words(said))):.0%}")
        if scenario.language != "en":
            for line in heard.lines:
                print("   ", line.start, line.text, "|", line.translation)
    for language, (w, wn, c, cn) in totals.items():
        print(f"{language}: WER {w / wn:.1%} of {wn} words, CER {c / cn:.1%}")
    result = {"calls": calls, "languages": {
        language: {"word_error_rate": w / wn, "words": wn, "character_error_rate": c / cn}
        for language, (w, wn, c, cn) in totals.items()}}
    (Path(__file__).parent / "results" / "speech.json").write_text(
        json.dumps(result, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
