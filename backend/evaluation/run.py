"""Measure an analysis setup on labelled fictional conversations.

    python -m evaluation.run dev                    every setup, on the development set
    python -m evaluation.run test --setup app       the app's own setup, on the held-out set
    python -m evaluation.run languages --setup app

Results go to evaluation/results. With --save, the figures are also stored in the database and
shown in the app. Everything runs on this computer.
"""

import argparse
import json
import platform
import sys
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import get_settings
from app.services import analysis
from app.services.analysis import evidence, ollama, prompts, rules
from app.services.analysis.schema import AnalysisUnavailable, Reported
from evaluation import dataset
from evaluation.metrics import Prediction, evaluate

RESULTS = Path(__file__).parent / "results"
CHUNK_LINES = 2  # about one live chunk

SIMPLE_CONTEXT = prompts.ROLE + prompts.CONTEXT + prompts.RULES
# name: (recipe, does it see the whole conversation, what it tests)
SETUPS = {
    "rules": (None, True, "Development rules, no AI"),
    "basic-chunks": (prompts.Recipe("basic", prompts.BASIC, prompts.SimpleAnswer), False,
                     "Basic prompt, each chunk read alone"),
    "context-chunks": (prompts.Recipe("context", SIMPLE_CONTEXT, prompts.SimpleAnswer), False,
                       "Contextual prompt, each chunk read alone"),
    "context-history": (prompts.Recipe("context", SIMPLE_CONTEXT, prompts.SimpleAnswer), True,
                        "Contextual prompt with the whole conversation"),
    "one-look": (replace(prompts.DEFAULT, version=f"{prompts.PROMPT_VERSION}-one-look", check=False),
                 True, "The app's setup without its second look"),
    "one-look-live": (
        replace(prompts.DEFAULT, version=f"{prompts.PROMPT_VERSION}-one-look", check=False), True,
        "Without the second look, reading the call again after every two lines"),
    "app-live": (prompts.DEFAULT, True,
                 "The app's setup, reading the call again after every two lines, as in a live call"),
    "app": (prompts.DEFAULT, True, "As above, and quotes and weighs each passage before deciding"),
}


def _alerts(findings) -> list[dict]:
    return [{"category": f.category.value, "priority": f.priority.value, "lines": f.lines,
             "confidence": f.confidence, "explanation": f.reasoning} for f in findings]


def predict(example: dataset.Example, setup: str) -> Prediction:
    recipe, history, _ = SETUPS[setup]
    lines = example.lines()
    began = time.perf_counter()
    prediction = Prediction(example.id, [])
    if setup.endswith("-live"):
        return _follow(example, lines, recipe)
    pieces = [lines] if history else [
        lines[i:i + CHUNK_LINES] for i in range(0, len(lines), CHUNK_LINES)
    ]
    for piece in pieces:
        if recipe is None:
            result = rules.analyze(piece, "en")[0]
        else:
            try:
                result, details = ollama.analyze(
                    piece, example.language, ongoing=not history, recipe=recipe
                )
            except AnalysisUnavailable as error:
                prediction.failed = str(error)
                continue
            for key, value in details.items():
                prediction.details[key] = prediction.details.get(key, 0) + value
        prediction.alerts += _alerts(result.findings)
        prediction.unclear += [{"category": u.category.value, "lines": u.lines}
                               for u in result.unclear]
        prediction.considered += len(result.considered)
    prediction.seconds = round(time.perf_counter() - began, 2)
    return prediction


def _follow(example: dataset.Example, lines, recipe) -> Prediction:
    """An alert raised in a live call stays, also when a later reading no longer supports it."""
    prediction, reported = Prediction(example.id, []), []
    began = time.perf_counter()
    for end in [*range(CHUNK_LINES, len(lines), CHUNK_LINES), len(lines)]:
        try:
            result, details = ollama.analyze(
                lines[:end], example.language, reported, ongoing=end < len(lines), recipe=recipe)
        except AnalysisUnavailable as error:
            prediction.failed = str(error)
            continue
        for key, value in details.items():
            prediction.details[key] = prediction.details.get(key, 0) + value
        for finding in result.findings:
            if not any(r.category == finding.category and evidence.near(r.lines, finding.lines)
                       for r in reported):
                prediction.alerts += [a | {"after_line": end - 1} for a in _alerts([finding])]
                reported.append(
                    Reported(len(reported) + 1, finding.category, finding.lines))
    prediction.seconds = round(time.perf_counter() - began, 2)
    return prediction


def with_safeguard(examples, predictions) -> list[Prediction]:
    """What an officer sees: alerts of the model plus those of the fixed emergency phrases."""
    return [
        Prediction(p.id, p.alerts + _alerts(analysis.emergencies(e.lines())), p.unclear,
                   p.considered, p.seconds, p.failed, p.details)
        for e, p in zip(examples, predictions, strict=True)
    ]


def _groups(examples, predictions) -> dict:
    """The same count for each sort of conversation, for sets that name it before a colon."""
    groups: dict[str, list] = {}
    for pair in zip(examples, predictions, strict=True):
        if ":" in pair[0].kind or pair[0].kind.startswith("explicit"):
            name = "explicit" if pair[0].kind.startswith("explicit") else pair[0].kind.split(":")[0]
            groups.setdefault(name, []).append(pair)
    return {
        name: {"conversations": len(pairs), "concerns": sum(e.positive for e, _ in pairs),
               "found": sum(e.positive and bool(p.alerts) for e, p in pairs),
               "right_category": sum(
                   bool({a["category"] for a in p.alerts} & {e.expected, *e.also})
                   for e, p in pairs if e.positive),
               "false_alarms": sum(not e.positive and bool(p.alerts) for e, p in pairs)}
        for name, pairs in groups.items()
    }


def _waiting(examples, predictions) -> dict | None:
    """In a call read step by step: how many lines after the deciding one the alert came. The last
    evidence line decides. Below zero means earlier, from what had been said until then."""
    late = [
        min(a["after_line"] for a in p.alerts) - max(e.evidence)
        for e, p in zip(examples, predictions, strict=True)
        if e.positive and p.alerts and all("after_line" in a for a in p.alerts)
    ]
    return {"alerts": len(late), "median_lines": sorted(late)[len(late) // 2],
            "most_lines": max(late)} if late else None


def _short(metrics: dict) -> str:
    d, share = metrics["detection"], metrics["right_category"]
    return (f"precision {d['precision']}  recall {d['recall']}  F1 {d['f1']}  "
            f"false alarms {d['fp']}/{metrics['negative']}  right category "
            f"{share['count']}/{share['of']}  macro-F1 {metrics['macro_f1']}  "
            f"emergency {metrics['emergency_recall']}  failed {metrics['failed_runs']}  "
            f"mean {metrics['seconds']['mean']} s")


def run(name: str, setup: str, save: bool, only: str | None = None, every: int = 1) -> dict:
    examples = [e for e in dataset.load(name) if not only or e.language == only][::every]
    recipe = SETUPS[setup][0]
    predictions = []
    for number, example in enumerate(examples, start=1):
        predictions.append(predict(example, setup))
        if number % 12 == 0:
            print(f"  {setup}: {number} of {len(examples)}", flush=True)
    metrics = evaluate(examples, predictions)
    combined = evaluate(examples, with_safeguard(examples, predictions))
    model = ollama.installed() if recipe else None
    report = {
        "dataset": name + (f"-{only}" if only else ""), "dataset_sha256": dataset.fingerprint(name),
        "setup": setup, "setup_means": SETUPS[setup][2],
        "engine": get_settings().ollama_model if recipe else rules.ENGINE,
        "model_digest": model.digest if model else None,
        "quantization": model.quantization if model else None,
        "prompt_version": recipe.version if recipe else None,
        "context_tokens": get_settings().ollama_context_tokens if recipe else None,
        "date": datetime.now(UTC).isoformat(timespec="seconds"), "python": platform.python_version(),
        "labels": "Written by the author of the conversations. No independent human review yet.",
        "metrics": metrics, "metrics_with_emergency_phrases": combined,
        "groups": _groups(examples, predictions), "waiting": _waiting(examples, predictions),
        "predictions": [p.__dict__ for p in predictions],
    }
    RESULTS.mkdir(exist_ok=True)
    target = RESULTS / f"{report['dataset']}--{setup}--{report['engine'].replace(':', '-')}.json"
    target.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{report['dataset']} / {setup}\n  model alone    {_short(metrics)}"
          f"\n  with phrases   {_short(combined)}", flush=True)
    if save:
        _store(report)
    return report


def _store(report: dict) -> None:
    from app.db import SessionLocal, create_schema
    from app.models import ModelEvaluation

    create_schema()
    with SessionLocal() as db:
        db.add(ModelEvaluation(
            dataset=report["dataset"], dataset_sha256=report["dataset_sha256"],
            setup=report["setup"], engine=report["engine"],
            prompt_version=report["prompt_version"],
            metrics={"model": report["metrics"],
                     "with_emergency_phrases": report["metrics_with_emergency_phrases"]},
        ))
        db.commit()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("dataset", choices=["dev", "tune", "test", "languages", "final", "duo_tune",
                                            "duo_final", "coded_tune", "coded_final"])
    parser.add_argument("--setup", action="append", choices=list(SETUPS))
    parser.add_argument("--every", type=int, default=1, metavar="N",
                        help="only each Nth conversation, for the slow way of reading live")
    parser.add_argument("--save", action="store_true", help="also show the result in the app")
    options = parser.parse_args()
    languages = {"languages": ("hi", "kn"), "final": ("en", "hi", "kn"),
                 "duo_tune": ("kn", "mixed", "en"), "duo_final": ("kn", "mixed", "en")}.get(
        options.dataset, (None,))
    try:
        for setup in options.setup or list(SETUPS):
            for language in languages:
                run(options.dataset, setup, options.save, language, options.every)
    except AnalysisUnavailable as error:
        print(error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
