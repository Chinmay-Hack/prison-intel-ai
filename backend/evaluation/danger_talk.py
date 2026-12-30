"""How the real local model reads dangerous words in all seven categories, meant and harmless.

    python -m evaluation.danger_talk seen            the half that may be looked at while repairing
    python -m evaluation.danger_talk unseen          the half that is measured once at the end
    python -m evaluation.danger_talk seen T01 N03    only these calls

Each call is read as in a live call: while it goes on, and again when it is over. The result is
written to evaluation/results, with every answer, so that each figure can be checked.
"""

import json
import sys
import time
from collections import defaultdict
from pathlib import Path

from app.services import analysis
from app.services.analysis import Line, Reported, prompts

DATA = Path(__file__).parent / "dataset" / "danger.txt"
RESULTS = Path(__file__).parent / "results"


def load(half: str | None = None) -> list[dict]:
    calls = []
    for row in DATA.read_text(encoding="utf-8").splitlines():
        if not row.strip() or row.startswith("#"):
            continue
        name, part, language, expected, kind, said = (cell.strip() for cell in row.split("|"))
        if half in (None, part):
            calls.append({
                "id": name, "half": part, "language": language, "kind": kind,
                "expected": [] if expected == "none" else expected.split(","),
                "lines": [text.strip() for text in said.split(" / ")]})
    return calls


def lines_of(call: dict) -> list[Line]:
    return [Line(i, i * 4.0, i * 4.0 + 3, text[2:].strip(), None,
                 "prison" if text[0] == "P" else "visitor") for i, text in enumerate(call["lines"])]


def read(call: dict) -> dict:
    lines, language = lines_of(call), "en" if call["language"] == "en" else "kn"
    alerts, notes = [], []
    # The fixed emergency phrases run beside the model in every live call.
    fixed = [f.category.value for f in analysis.emergencies(lines)]
    reported: list[Reported] = []
    began = time.perf_counter()
    for moment in ("during", "end"):
        outcome = analysis.analyze(lines, language, reported=reported, ongoing=moment == "during")
        if outcome.status != "completed":
            sys.exit(outcome.note)
        for finding in outcome.result.findings:
            alerts.append({"moment": moment, "category": finding.category.value,
                           "priority": finding.priority.value, "confidence": finding.confidence,
                           "lines": finding.lines, "why": finding.reasoning})
            reported.append(Reported(len(reported) + 1, finding.category, finding.lines))
        notes += [f"{moment}, unclear, {u.category.value}: {u.reason}" for u in outcome.result.unclear]
        notes += [f"{moment}, harmless: {c.reason}" for c in outcome.result.considered]
        if alerts and call["expected"]:
            break  # an alert that was raised stays, so the end cannot change the result
    return {**call, "alerts": alerts, "notes": notes, "fixed_phrases": fixed,
            "seconds": round(time.perf_counter() - began, 1)}


def summary(results: list[dict]) -> str:
    groups = defaultdict(list)
    for r in results:
        if r["expected"]:
            groups[r["expected"][0]].append(r)
            groups[f"language {r['language']}"].append(r)
            groups["coded" if r["kind"] == "coded" else "said openly"].append(r)
            groups["all concerns"].append(r)
        else:
            groups["harmless " + r["kind"]].append(r)
            groups["harmless, all"].append(r)
    rows = []
    for name in sorted(groups):
        group = groups[name]
        found = [r for r in group if r["alerts"] or r["fixed_phrases"]]
        if group[0]["expected"]:
            right = [r for r in found
                     if ({a["category"] for a in r["alerts"]} | set(r["fixed_phrases"])) & set(r["expected"])]
            early = [r for r in found if r["fixed_phrases"] or r["alerts"][0]["moment"] == "during"]
            rows.append(f"{name:26} found {len(found)}/{len(group)}  right category {len(right)}/{len(group)}"
                        f"  during the call {len(early)}/{len(group)}"
                        f"  missed {[r['id'] for r in group if r not in found]}")
        else:
            critical = [r["id"] for r in found if any(a["priority"] == "critical" for a in r["alerts"])]
            rows.append(f"{name:26} false alerts {len(found)}/{len(group)} {[r['id'] for r in found]}"
                        f"  critical {critical}")
    return "\n".join(rows)


def main() -> None:
    half, only = sys.argv[1], set(sys.argv[2:])
    results = []
    for call in load(half):
        if only and call["id"] not in only:
            continue
        r = read(call)
        results.append(r)
        good = bool(r["alerts"] or r["fixed_phrases"]) == bool(r["expected"])
        print("ok  " if good else "MISS" if r["expected"] else "FALSE", r["id"],
              [f"{a['moment']} {a['category']}/{a['priority']}" for a in r["alerts"]], r["fixed_phrases"],
              "" if good else r["notes"][:3] or [a["why"] for a in r["alerts"]], flush=True)
    print(summary(results), flush=True)
    if not only:
        RESULTS.mkdir(exist_ok=True)
        target = RESULTS / f"danger-{half}--{prompts.PROMPT_VERSION}.json"
        target.write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
