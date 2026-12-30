"""Turn predictions into figures. Every figure comes with the counts it was made from."""

from collections import Counter
from dataclasses import dataclass, field
from math import sqrt

from app.models import Category, Priority
from evaluation.dataset import Example

RANK = {priority.value: rank for rank, priority in enumerate(Priority)}


@dataclass
class Prediction:
    id: str
    alerts: list[dict]  # {category, priority, lines, confidence}
    unclear: list[dict] = field(default_factory=list)
    considered: int = 0
    seconds: float = 0
    failed: str | None = None
    details: dict = field(default_factory=dict)


def ratio(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


def interval(part: int, whole: int) -> list[float] | None:
    """95% Wilson interval: how far the true rate could be from the measured one."""
    if not whole:
        return None
    z, share = 1.96, part / whole
    centre = (share + z * z / (2 * whole)) / (1 + z * z / whole)
    spread = z * sqrt(share * (1 - share) / whole + z * z / (4 * whole**2)) / (1 + z * z / whole)
    return [round(max(0, centre - spread), 3), round(min(1, centre + spread), 3)]


def scores(tp: int, fp: int, fn: int, tn: int | None = None) -> dict:
    result = {
        "tp": tp, "fp": fp, "fn": fn,
        "precision": ratio(tp, tp + fp), "precision_95": interval(tp, tp + fp),
        "recall": ratio(tp, tp + fn), "recall_95": interval(tp, tp + fn),
        "f1": ratio(2 * tp, 2 * tp + fp + fn),
        "false_negative_rate": ratio(fn, tp + fn),
    }
    if tn is not None:
        result |= {"tn": tn, "specificity": ratio(tn, tn + fp),
                   "false_positive_rate": ratio(fp, tn + fp)}
    return result


def main_category(prediction: Prediction) -> str:
    """The most serious alert decides which column of the confusion matrix counts."""
    if not prediction.alerts:
        return "none"
    return max(prediction.alerts, key=lambda alert: RANK[alert["priority"]])["category"]


def evaluate(examples: list[Example], predictions: list[Prediction]) -> dict:
    pairs = list(zip(examples, predictions, strict=True))
    assert all(e.id == p.id for e, p in pairs)
    judged = [(e, p) for e, p in pairs if e.expected != "ambiguous"]
    count = Counter((e.positive, bool(p.alerts)) for e, p in judged)

    per_category, macro = {}, []
    for category in (c.value for c in Category):
        tp = fp = fn = tn = 0
        for example, prediction in judged:
            named = {alert["category"] for alert in prediction.alerts}
            if example.expected == category:
                tp, fn = tp + (category in named), fn + (category not in named)
            elif category in named and category not in example.also:
                fp += 1
            else:
                tn += 1
        per_category[category] = scores(tp, fp, fn, tn)
        if tp + fn:
            macro.append(per_category[category]["f1"] or 0)

    matrix: dict[str, Counter] = {}
    for example, prediction in pairs:
        matrix.setdefault(example.expected, Counter())[main_category(prediction)] += 1

    positives = [(e, p) for e, p in judged if e.positive]
    right = [(e, p) for e, p in positives
             if {a["category"] for a in p.alerts} & {e.expected, *e.also}]
    cited = quoted_right = wanted = 0
    for example, prediction in right:
        accepted = {example.expected, *example.also}
        lines = {n for a in prediction.alerts if a["category"] in accepted for n in a["lines"]}
        cited, wanted = cited + len(lines), wanted + len(example.evidence)
        quoted_right += len(lines & set(example.evidence))

    ambiguous = Counter()
    for example, prediction in pairs:
        if example.expected == "ambiguous":
            worst = max((RANK[a["priority"]] for a in prediction.alerts), default=-1)
            ambiguous["alert, high or critical" if worst >= RANK["high"]
                      else "alert, low or medium" if worst >= 0
                      else "listed as unclear" if prediction.unclear else "not mentioned"] += 1

    rated = [(a["confidence"], e.positive) for e, p in judged for a in p.alerts
             if a.get("confidence") is not None]
    seconds = sorted(p.seconds for _, p in pairs)
    emergency = per_category[Category.EMERGENCY_DISTRESS.value]
    details = Counter()
    for _, prediction in pairs:
        details.update({k: v for k, v in prediction.details.items() if isinstance(v, (int, float))})
    return {
        "conversations": len(pairs), "positive": len(positives),
        "negative": len(judged) - len(positives), "ambiguous": len(pairs) - len(judged),
        "detection": scores(count[True, True], count[False, True], count[True, False],
                            count[False, False]),
        "right_category": {"count": len(right), "of": len(positives),
                           "share": ratio(len(right), len(positives)),
                           "share_95": interval(len(right), len(positives))},
        "macro_f1": round(sum(macro) / len(macro), 3) if macro else None,
        "per_category": per_category,
        "emergency_recall": emergency["recall"], "emergency_recall_95": emergency["recall_95"],
        "confusion": {expected: dict(row) for expected, row in matrix.items()},
        "evidence": {"lines_cited": cited, "lines_expected": wanted, "lines_right": quoted_right,
                     "precision": ratio(quoted_right, cited), "recall": ratio(quoted_right, wanted),
                     "quotes": details["quotes"], "quotes_not_in_transcript": details["quotes_invented"],
                     "quotes_with_wrong_line_number": details["quotes_moved"]},
        "ambiguous_outcomes": dict(ambiguous),
        "failed_runs": sum(bool(p.failed) for _, p in pairs),
        "own_rating": {
            "alerts": len(rated),
            "mean_on_real_concerns": _mean([r for r, good in rated if good]),
            "mean_on_false_alarms": _mean([r for r, good in rated if not good]),
        },
        "seconds": {"mean": _mean(seconds), "median": round(seconds[len(seconds) // 2], 2),
                    "p95": round(seconds[int(0.95 * (len(seconds) - 1))], 2), "max": seconds[-1]},
        "tokens": {"prompt": details["prompt_tokens"], "answer": details["answer_tokens"]},
        "missed": [e.id for e, p in positives if not p.alerts],
        "wrong_category": [f"{e.id} {main_category(p)}" for e, p in positives
                           if p.alerts and (e, p) not in right],
        "false_alarms": [f"{e.id} {main_category(p)} ({e.kind})" for e, p in judged
                         if not e.positive and p.alerts],
    }


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 3) if values else None
