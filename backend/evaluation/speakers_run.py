"""How well two voices on one channel are told apart. Diarization error on made-up calls.

    python -m evaluation.speakers_run WORK CONDITION [--tune] [--split 0.6] [--window 30]
    python -m evaluation.speakers_run WORK join

WORK comes from evaluation.speech_compare prepare. Thresholds are chosen with --tune, which uses
one half of the clips; the reported figures use only the other half.

The voices are real people: Kannada speakers of the FLEURS set, cut into turns and mixed into calls,
because no authorised prison calls exist. FLEURS does not say which clips share a speaker, so a
"call" uses one clip for each side, which are different people unless chance picked one person
twice. The engine follows the call in steps of 4 seconds, as it does live.
"""

import argparse
import json
import random
import time
from pathlib import Path

import numpy as np

from app.models import Side
from app.services import speakers

RATE, STEP = 16_000, 0.05
CONDITIONS = ("alternating", "short answers", "interruptions", "telephone+noise")


def make(rng, sounds, names, condition):
    from evaluation.speech_compare import noisy, telephone

    a, b = (sounds[n] for n in rng.sample(names, 2))
    a, b = (x / (np.abs(x).max() or 1) * 0.6 for x in (a, b))
    speech = [spoken(a), spoken(b)]
    places, out, truth, at = [0, 0], np.zeros(RATE * 120, np.float32), [], 0.5
    for turn in range(40):
        who = turn % 2
        long = rng.uniform(0.6, 1.2) if condition == "short answers" and who else rng.uniform(1.8, 4)
        voice = (a, b)[who]
        piece = voice[places[who]:places[who] + int(long * RATE)]
        if piece.size < 0.4 * RATE:
            break
        first = places[who] / RATE
        places[who] += piece.size
        start = int(at * RATE)
        out[start:start + piece.size] += piece
        # The pauses inside a reading are nobody's speech.
        for begins, ends in speech[who]:
            begins, ends = max(begins, first), min(ends, first + piece.size / RATE)
            if ends > begins:
                truth.append((at + begins - first, at + ends - first, who))
        at += piece.size / RATE + (rng.uniform(-0.8, 0.1) if condition == "interruptions"
                                   else rng.uniform(0.3, 0.8))
    out = out[:int((at + 1) * RATE)]
    return (noisy(telephone(out), 5) if condition == "telephone+noise" else out), truth


def spoken(voice):
    """Where a clean reading holds speech, by the voice detector that also serves the engine."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    found = get_speech_timestamps(
        voice, VadOptions(min_silence_duration_ms=300, speech_pad_ms=30))
    return [(s["start"] / RATE, s["end"] / RATE) for s in found]


def follow(samples):
    """Labels as the live engine gives them: each moment is judged once, when it was heard."""
    separator, labels, done = speakers.Separator(), [], 0.0
    length = samples.size / RATE
    end = 0.0
    while done < length:
        end = min(length, end + 4)
        turns = separator.turns(samples, end)
        until = length if end >= length else end - 1
        while done < until:
            now = [t.side for t in turns if t.start <= done < t.end]
            labels.append(set(now))
            done += STEP
    return labels


def score(labels, truth):
    """Time that is missed, invented or given to the wrong voice, for the best pairing."""
    best = None
    for pairing in ((Side.SPEAKER_1, Side.SPEAKER_2), (Side.SPEAKER_2, Side.SPEAKER_1)):
        wrong = unknown = missed = extra = total = 0
        for i, found in enumerate(labels):
            said = {pairing[w] for s, e, w in truth if s <= i * STEP < e}
            total += len(said)
            named = found - {Side.UNKNOWN}
            unknown += min(len(said), len(found) - len(named))
            missed += max(0, len(said) - len(found))
            extra += max(0, len(found) - len(said))
            wrong += max(0, min(len(said), len(named)) - len(said & named))
        result = [wrong, unknown, missed, extra, total]
        if best is None or sum(result[:4]) < sum(best[:4]):
            best = result
    return best


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    parser.add_argument("condition", choices=[*CONDITIONS, "join"])
    parser.add_argument("--tune", action="store_true")
    parser.add_argument("--split", default="")
    parser.add_argument("--window", type=float, default=speakers.WINDOW_SECONDS)
    parser.add_argument("--calls", type=int, default=8)
    args = parser.parse_args()
    if args.condition == "join":
        report = {c: json.loads(path.read_text()) for c in CONDITIONS
                  if (path := args.work / f"speakers-{c.replace('+', '-')}.json").is_file()}
        (Path(__file__).parent / "results" / "speakers.json").write_text(json.dumps(report, indent=1))
        print(json.dumps(report, indent=1))
        return
    speakers.WINDOW_SECONDS = args.window
    if args.split:
        speakers.SPLIT_THRESHOLD = float(args.split)
    rng = random.Random(f"{args.condition}{args.tune}")
    sounds = np.load(args.work / "sounds.npz")
    items = json.loads((args.work / "items.json").read_text(encoding="utf-8"))
    names = sorted(i["id"] for i in items if i["condition"] == "clean" and i["parts"][0][3] > 9)
    names = names[::2] if args.tune else names[1::2]
    sums, seconds, audio = np.zeros(5), 0.0, 0.0
    for _ in range(args.calls):
        samples, truth = make(rng, sounds, names, args.condition)
        began = time.perf_counter()
        labels = follow(samples)
        seconds += time.perf_counter() - began
        audio += samples.size / RATE
        sums += score(labels, truth)
    wrong, unknown, missed, extra, total = (float(x) for x in sums)
    result = {
        "error_rate": round((wrong + unknown + missed + extra) / total, 3),
        "wrong_voice": round(wrong / total, 3), "unknown": round(unknown / total, 3),
        "missed": round(missed / total, 3), "invented": round(extra / total, 3),
        "seconds_per_audio_minute": round(seconds / audio * 60, 1), "calls": args.calls,
    }
    print(args.condition, args.split, args.window, result, flush=True)
    if not args.tune:
        (args.work / f"speakers-{args.condition.replace('+', '-')}.json").write_text(json.dumps(result))


if __name__ == "__main__":
    main()
