"""Fair second round of the Kannada speech comparison, on the same sounds for every setup.

    python -m evaluation.speech_route WORK LARGE NAME=FOLDER [NAME=FOLDER ...]

Adds everyday Kannada sentences from our own scenarios, read by a computer voice over a simulated
telephone line. No model can have been trained on them, which is not true of the human clips.
It also tests the setup that would really be used: large-v3 names the language of each stretch of
speech, and only the Kannada stretches go to a Kannada model.
"""

import json
import sys
from pathlib import Path

import numpy as np

from evaluation import dataset
from evaluation.speech_compare import LANGUAGES, RATE, small_pieces, telephone


def everyday(work: Path) -> None:
    from app import voices

    items = json.loads((work / "items.json").read_text(encoding="utf-8"))
    if any(item["set"] == "everyday" for item in items):
        return
    texts = [text for name in ("languages", "duo_tune") for example in dataset.load(name)
             if example.language == "kn" for text in example.texts if len(text.split()) >= 3]
    sounds = dict(np.load(work / "sounds.npz"))
    for n, text in enumerate(dict.fromkeys(texts)):
        # The voice does not know the invisible joiners that only shape the letters.
        spoken = voices.speak("kan", text.replace("\u200c", "").replace("\u200d", ""),
                              (0.88, 1.0, 1.12)[n % 3])
        silence = np.zeros(RATE // 2, np.float32)
        sounds[f"everyday-{n}"] = telephone(np.concatenate([silence, spoken, silence]))
        items.append({"id": f"everyday-{n}", "set": "everyday", "condition": "computer voice",
                      "parts": [["kn", text, 0.5, 0.5 + spoken.size / RATE]]})
    np.savez(work / "sounds.npz", **sounds)
    (work / "items.json").write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    from app.services import speech

    speech._add_gpu_libraries()
    from faster_whisper import WhisperModel

    work, everyone = Path(sys.argv[1]), dict(arg.split("=", 1) for arg in sys.argv[3:])
    everyday(work)
    items = json.loads((work / "items.json").read_text(encoding="utf-8"))
    models = {name: WhisperModel(folder, device="cuda", compute_type="int8_float16")
              for name, folder in {"large-v3": sys.argv[2], **everyone}.items()}
    sounds = np.load(work / "sounds.npz")

    def named(clip: np.ndarray) -> str:
        shares = dict(models["large-v3"].detect_language(clip)[2])
        return max(LANGUAGES, key=lambda code: shares.get(code, 0))

    def hear(name: str, clip: np.ndarray, start: float, language: str) -> list:
        plain = name != "large-v3"
        segments, _ = models[name].transcribe(
            clip, language=language, beam_size=5, condition_on_previous_text=False,
            word_timestamps=not plain, without_timestamps=plain)
        return [[language, round(start + s.start, 2), round(start + s.end, 2), s.text.strip()]
                for s in segments]

    part = work / "route.part"  # a run that is stopped goes on from here
    done = [json.loads(line) for line in part.read_text(encoding="utf-8").splitlines()] \
        if part.is_file() else []
    for item in items:
        if any(result["id"] == item["id"] for result in done):
            continue
        samples = sounds[item["id"]]
        cuts = small_pieces(samples)
        pieces = [(a, samples[int(a * RATE):int(b * RATE)])
                  for a, b in zip(cuts[::2], cuts[1::2], strict=True)]
        result = {"id": item["id"], "named": [named(clip) for _, clip in pieces]}
        if item["set"] != "human":  # for those only the named language is new
            whole = speech._pieces(samples) or [0, samples.size / RATE]
            result["routed"] = {name: [] for name in models}
            for (a, clip), language in zip(pieces, result["named"], strict=True):
                large = hear("large-v3", clip, a, language)
                for name in models:
                    result["routed"][name] += (
                        hear(name, clip, a, "kn")
                        if language == "kn" and name != "large-v3" else large)
            if item["set"] == "everyday":
                result["fixed"] = {name: [
                    line for a, b in zip(whole[::2], whole[1::2], strict=True)
                    for line in hear(name, samples[int(a * RATE):int(b * RATE)], a, "kn")
                ] for name in models}
        done.append(result)
        with part.open("a", encoding="utf-8") as file:
            file.write(json.dumps(result, ensure_ascii=False) + "\n")

    kinds, named_right = {i["id"]: f"{i['set']}: {i['condition']}" for i in items}, {}
    for result in done:
        if "mixed" not in kinds[result["id"]]:
            count = named_right.setdefault(kinds[result["id"]], [0, 0])
            count[0] += result["named"].count("kn")
            count[1] += len(result["named"])
    (Path(__file__).parent / "results" / "speech-language.json").write_text(
        json.dumps(named_right, indent=1), encoding="utf-8")
    print("stretches of Kannada named Kannada by large-v3:", named_right)
    for name in models:
        path = work / f"heard-{name}.json"
        before = json.loads(path.read_text(encoding="utf-8"))
        before["items"] = [i for i in before["items"] if not i["id"].startswith("everyday")]
        before["items"] += [{"id": r["id"], "seconds": 0, "lines": r["fixed"][name]}
                            for r in done if "fixed" in r]
        path.write_text(json.dumps(before, ensure_ascii=False), encoding="utf-8")
        label = "large-v3 by stretch" if name == "large-v3" else f"large-v3 + {name}"
        (work / f"heard-route-{name}.json").write_text(json.dumps({
            "name": label, "memory_mb": None,
            "items": [{"id": r["id"], "seconds": 0, "lines": r["routed"][name]}
                      for r in done if "routed" in r]}, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
