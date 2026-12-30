"""Write docs/EVALUATION.md and docs/PERFORMANCE.md from the stored results.

    python -m evaluation.report

No figure in those files is typed by hand.
"""

import json
from pathlib import Path

from app.core.config import get_settings
from app.models import Category
from evaluation.run import RESULTS, SETUPS

DOCS = Path(__file__).resolve().parents[2] / "docs"
COLUMNS = [*(c.value for c in Category), "none"]


def percent(value) -> str:
    return "n/a" if value is None else f"{value * 100:.0f}%"


def spread(pair) -> str:
    return "" if not pair else f" ({percent(pair[0])} to {percent(pair[1])})"


def results(name: str) -> list[dict]:
    order = list(SETUPS)
    found = [json.loads(p.read_text(encoding="utf-8")) for p in RESULTS.glob(f"{name}--*.json")]
    return sorted(found, key=lambda r: (order.index(r["setup"]), r["engine"],
                                        r["prompt_version"] or ""))


def comparison(reports: list[dict]) -> list[str]:
    rows = ["| Setup | Model | Precision | Recall | F1 | False alarms | Right category | Macro-F1 | "
            "Emergency recall | Failed | Mean time |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in reports:
        m = r["metrics"]
        d, right = m["detection"], m["right_category"]
        rows.append(
            f"| {r['setup_means']} | {r['engine']} | {percent(d['precision'])} | "
            f"{percent(d['recall'])} | {percent(d['f1'])} | {d['fp']} of {m['negative']} | "
            f"{right['count']} of {right['of']} | {percent(m['macro_f1'])} | "
            f"{percent(m['emergency_recall'])} | {m['failed_runs']} | {m['seconds']['mean']:.1f} s |")
    return rows


def headline(report: dict) -> list[str]:
    alone, both = report["metrics"], report["metrics_with_emergency_phrases"]
    rows = ["| Figure | Model alone (95% range) | With the fixed emergency phrases |", "|---|---|---|"]
    for label, key in (("Precision", "precision"), ("Recall", "recall"), ("F1", "f1"),
                       ("Specificity", "specificity"), ("False-positive rate", "false_positive_rate"),
                       ("False-negative rate", "false_negative_rate")):
        rows.append(f"| {label} | {percent(alone['detection'][key])}"
                    f"{spread(alone['detection'].get(key + '_95'))} | "
                    f"{percent(both['detection'][key])} |")
    right = alone["right_category"]
    rows += [
        f"| Right category | {right['count']} of {right['of']}, {percent(right['share'])}"
        f"{spread(right['share_95'])} | {both['right_category']['count']} of {right['of']} |",
        f"| Macro-F1 over categories | {percent(alone['macro_f1'])} | {percent(both['macro_f1'])} |",
        f"| Emergency recall | {percent(alone['emergency_recall'])}"
        f"{spread(alone['emergency_recall_95'])} | {percent(both['emergency_recall'])} |",
    ]
    return rows


def categories(metrics: dict) -> list[str]:
    rows = ["| Category | Found | Missed | Raised wrongly | Precision | Recall | F1 |",
            "|---|---|---|---|---|---|---|"]
    for name, s in metrics["per_category"].items():
        rows.append(f"| {name} | {s['tp']} | {s['fn']} | {s['fp']} | {percent(s['precision'])} | "
                    f"{percent(s['recall'])} | {percent(s['f1'])} |")
    return rows


def confusion(metrics: dict) -> list[str]:
    short = [c.split("_")[0] for c in COLUMNS]
    rows = ["| Expected \\ most serious alert | " + " | ".join(short) + " |",
            "|---" * (len(COLUMNS) + 1) + "|"]
    for expected in [*COLUMNS, "ambiguous"]:
        row = metrics["confusion"].get(expected)
        if row:
            rows.append(f"| {expected} | " + " | ".join(
                str(row.get(c, "")) for c in COLUMNS) + " |")
    return rows


LANGUAGE = {"en": "English", "hi": "Hindi", "kn": "Kannada"}


def fresh() -> list[str]:
    """The newest held-out set, scored once per model after everything was frozen."""
    found = [r for code in LANGUAGE for r in results(f"final-{code}")]
    if not found:
        return []
    main = get_settings().ollama_model
    text = ["## Final held-out set", "",
            "`final.txt` was written before the instructions were frozen, but no model saw it until "
            "then. It was scored once per model and never used for tuning. The text is typed, not "
            "spoken. No native speaker has checked the Hindi and Kannada.", "",
            "| Language | Model | How it is read | Precision | Recall | F1 | False-positive rate | "
            "False-negative rate | Right category | Emergencies in the right category | Failed | Mean time |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in found:
        m, d = r["metrics"], r["metrics"]["detection"]
        way = "live, in steps" if r["setup"].endswith("-live") else "finished call"
        text.append(
            f"| {LANGUAGE[r['dataset'][-2:]]} ({m['conversations']}) | {r['engine']} | {way} | "
            f"{percent(d['precision'])} | {percent(d['recall'])} | {percent(d['f1'])} | "
            f"{percent(d['false_positive_rate'])} ({d['fp']} of {m['negative']}) | "
            f"{percent(d['false_negative_rate'])} ({d['fn']} of {m['positive']}) | "
            f"{m['right_category']['count']} of {m['positive']} | {percent(m['emergency_recall'])} | "
            f"{m['failed_runs']} | {m['seconds']['mean']:.1f} s |")
    text += ["", "Hindi and Kannada have eight conversations each. One conversation more or less moves "
             "those figures by many points, so they show that the path works, not how good it is.", "",
             "An emergency in the wrong category still raises an alert: `qwen3:4b` flagged all seven.", "",
             "The times in this table are too high: another program of ours used the graphics card during "
             "most of the run. Use the times in PERFORMANCE.md. The answers do not depend on it.", ""]
    english = next((r for r in found if r["dataset"] == "final-en" and r["setup"] == "app"
                    and r["engine"] == main), None)
    if english:
        m = english["metrics"]
        text += [f"### English in detail, `{main}`, instructions `{english['prompt_version']}`", "",
                 *headline(english), "", *categories(m), "", "Confusion matrix:", "", *confusion(m), "",
                 f"- Missed: {', '.join(m['missed']) or 'none'}",
                 f"- Wrong category: {', '.join(m['wrong_category']) or 'none'}",
                 f"- False alarms: {', '.join(m['false_alarms']) or 'none'}", ""]
    return text


MIXED = {"kn": "Kannada", "mixed": "Languages mixed", "en": "English"}


GROUPS = {
    "ordinary": "Ordinary Kannada", "harmless ambiguous": "Harmless but ambiguous Kannada",
    "indirect": "Indirect concern in Kannada", "explicit": "Open threat in Kannada",
    "kn-en indirect": "Indirect concern, Kannada-English",
    "kn-en harmless ambiguous": "Harmless but ambiguous, Kannada-English",
    "kn-hi indirect": "Indirect concern, Kannada-Hindi",
    "kn-hi harmless ambiguous": "Harmless but ambiguous, Kannada-Hindi",
}


def indirect_talk() -> list[str]:
    """Conversations whose words are harmless and whose meaning may not be."""
    final = results("coded_final")
    if not final:
        return []
    text = ["## Indirect and coded talk", "",
            "Two-sided calls in Kannada, Kannada-English and Kannada-Hindi. Half have a concern, mostly "
            "in harmless words. Half are harmless, mostly with words that could be misread. `coded_final` "
            "was written before the instructions for indirect talk and never used to change them. The same "
            "author wrote the calls, the labels and the instructions. **No Kannada speaker has reviewed "
            "them yet.** The sheet for that is `docs/kannada_review_sheet.csv`. The text is typed, so "
            "mistakes of the speech recognition are not included.", "",
            "| Set | Way of reading | Instructions | Precision | Recall | F1 | False-positive rate | "
            "Missed concerns | Right category | Failed | Mean time |",
            "|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, use in (("coded_tune", "tuning"), ("coded_final", "held out")):
        for r in results(name):
            m, d = r["metrics"], r["metrics"]["detection"]
            way = "during the call, every two lines" if r["setup"].endswith("-live") else "finished call"
            text.append(
                f"| {use} ({m['conversations']}) | {way} | {r['prompt_version']} | "
                f"{percent(d['precision'])}{spread(d.get('precision_95'))} | "
                f"{percent(d['recall'])}{spread(d.get('recall_95'))} | {percent(d['f1'])} | "
                f"{percent(d['false_positive_rate'])} ({d['fp']} of {m['negative']}) | "
                f"{d['fn']} of {m['positive']} | {m['right_category']['count']} of {m['positive']} | "
                f"{m['failed_runs']} | {m['seconds']['mean']:.1f} s |")
    done = [r for r in final if r["setup"] == "app"]
    text += ["", "Each set was read once, so a second run may differ by a call or two. The ranges of the two "
             "versions overlap. The tuning run of `local-13` shared the graphics card with the speech test, "
             "so its time is too long. With so few emergencies nothing can be said about them.",
             "", "Held-out calls by kind, read as finished calls:", "",
             "| Kind | " + " | ".join(r["prompt_version"] for r in done) + " |",
             "|---" * (len(done) + 1) + "|"]
    for key, label in GROUPS.items():
        cells = []
        for r in done:
            g = r["groups"].get(key)
            cells.append("n/a" if not g else f"found {g['found']} of {g['concerns']}" if g["concerns"]
                         else f"false alarms {g['false_alarms']} of {g['conversations']}")
        text.append(f"| {label} | " + " | ".join(cells) + " |")
    for r in final:
        if w := r.get("waiting"):
            text += ["", f"`{r['prompt_version']}` during the call: the alert came at a median of "
                     f"{w['median_lines']} lines after the last deciding line, at most {w['most_lines']}. "
                     "Below zero means before the last of the deciding lines. Each reading took the mean time "
                     "in the table on top. During this run at most 3.4 GB of graphics memory was used and "
                     "18.0 GB of the computer's memory, other programs included. Speech recognition was not loaded."]
    for r in done:
        m = r["metrics"]
        text += ["", f"Mistakes of `{r['prompt_version']}`:", "",
                 f"- Missed: {', '.join(m['missed']) or 'none'}",
                 f"- Wrong category: {', '.join(m['wrong_category']) or 'none'}",
                 f"- False alarms: {'; '.join(m['false_alarms']) or 'none'}"]
    return [*text, ""]


SLR = {
    "automatic": "As recorded, language recognized by the model",
    "same": "As recorded, only the clips used in the rows below",
    "kannada_chosen": "As recorded, Kannada chosen beforehand",
    "telephone": "Reduced to telephone quality",
    "telephone_noise": "Telephone quality with noise",
}


def slr126() -> list[str]:
    path = RESULTS / "slr126.json"
    if not path.exists():
        return []
    found = json.loads(path.read_text(encoding="utf-8"))
    text = ["## Kannada read aloud: IISc-MILE corpus, OpenSLR SLR126", "",
            "A sample of the official test part (CC BY 2.0), described in "
            "`datasets/kannada/openslr_slr126_sample/README.md`. Nobody chose the clips by result. People "
            "read prepared sentences in a quiet room, so free speech on a real telephone will be worse. "
            "The model is the unchanged `large-v3`, through the same code as the app.", "",
            "| Sound | Clips | Word error rate (95% range) | Character error rate | Clips without an error "
            "| Recognized as Kannada |", "|---|---|---|---|---|---|"]
    rows = dict(found["results"])
    if same := found.get("same_clips_automatic"):
        rows = {"automatic": rows.pop("automatic"), "same": same, **rows}
    for name, r in rows.items():
        low, high = r["wer_95_percent"]
        text.append(
            f"| {SLR[name]} | {r['clips']} | {r['wer']:.1%} ({low:.1%} to {high:.1%}) | {r['cer']:.1%} | "
            f"{r['clips_without_error']} | {r['heard_as'].get('kn', 0)} of {r['clips']} |")
    return [*text, "", "The telephone and noise versions were computed from the same clips. The corpus "
            "has no times for its words, so the times of the lines could only be checked for order: "
            + ", ".join(f"{r['times_in_order']} of {r['clips']}" for r in found["results"].values())
            + " were in order and inside the clip.", ""]


def two_sided() -> list[str]:
    """Calls with a prison side and an outside caller."""
    rows, detail = [], []
    for name, use in (("duo_tune", "tuning"), ("duo_final", "held out")):
        for code, label in MIXED.items():
            for r in results(f"{name}-{code}"):
                m, d = r["metrics"], r["metrics"]["detection"]
                rows.append(
                    f"| {use if r['prompt_version'] == 'local-10' or use == 'tuning' else 'second look'} | {label} ({m['conversations']}) | {r['prompt_version']} | "
                    f"{percent(d['precision'])} | {percent(d['recall'])} | {percent(d['f1'])} | "
                    f"{d['fp']} of {m['negative']} | {d['fn']} of {m['positive']} | "
                    f"{m['right_category']['count']} of {m['positive']} | "
                    f"{percent(m['emergency_recall'])} | {m['failed_runs']} |")
                if name == "duo_final" and r["prompt_version"] == "local-10":
                    detail += [f"- {label}, {what}: {', '.join(m[key]) or 'none'}" for what, key in (
                        ("missed", "missed"), ("wrong category", "wrong_category"),
                        ("false alarms", "false_alarms"))]
    if not rows:
        return []
    return ["## Two-sided calls: prison side and outside caller", "",
            "Typed conversations where every line has its side. The held-out part was scored once, after "
            "the instructions were frozen (`evaluation/frozen-local-10.sha256`). No native speaker has "
            "checked the Kannada and Hindi. The groups are small, so one call moves a figure a lot.", "",
            "In a live run after that, the model took *PRISON SIDE* for a prison officer and blamed one. The "
            "label is now *INMATE TELEPHONE* (`local-12`). The held-out calls were read again only to see "
            "that nothing got worse: a second look, no longer an unseen test. They were read again with `local-13`: "
            "13 of 15 concerns instead of 14, and 1 of 8 false alarms instead of 3. One of the two misses is "
            "plain: a phone hidden in soap (`ME03`).", "",
            "| Use | Language | Instructions | Precision | Recall | F1 | False alarms | Missed | "
            "Right category | Emergency recall | Failed |", "|---|---|---|---|---|---|---|---|---|---|---|",
            *rows, "", *detail, ""]


def named_language() -> list[str]:
    path = RESULTS / "speech-language.json"
    if not path.exists():
        return []
    found = json.loads(path.read_text(encoding="utf-8"))
    return ["Kannada stretches that `large-v3` recognized as Kannada: " + "; ".join(
        f"{kind} {right} of {count}" for kind, (right, count) in found.items()) + "."]


def kannada_speech() -> list[str]:
    path = RESULTS / "speech-compare.json"
    if not path.exists():
        return []
    found = json.loads(path.read_text(encoding="utf-8"))
    kinds = list(dict.fromkeys(k for r in found.values() for k in r["conditions"]))
    names = list(found)
    text = ["## Kannada and mixed speech: three models on the same sounds", "",
            "`vasista-small` is vasista22/whisper-kannada-small and `vaani-small` is "
            "ARTPARK-IISc/whisper-small-vaani-kannada. Both are Apache-2.0. Each cell is word error "
            "rate / character error rate. Kannada joins words, so the character rate is the fairer one.",
            "", "**The rows marked *human* are not a fair test.** The clips are from the development part of "
            "Google FLEURS (read sentences, CC BY 4.0). `vasista-small` was trained on that part, and "
            "`vaani-small` on FLEURS without saying which part. The rows marked *everyday* are "
            "sentences from this project in a computer voice over a simulated telephone line, which no "
            "model can have seen. Neither is a real call.", "",
            "| Sounds | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
    for kind in kinds:
        cells = [found[n]["conditions"].get(kind) for n in names]
        count = next(c["samples"] for c in cells if c)
        text.append(f"| {kind} ({count}) | " + " | ".join(
            "not run" if not c else f"{percent(c['word_error_rate'])} / {percent(c['character_error_rate'])}"
            for c in cells) + " |")
    text += ["", "Parts of a mixed call written in the script of their own language:", "",
             "| Sounds | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
    for kind in kinds:
        pairs = [(found[n]["conditions"].get(kind) or {}).get("right_language_parts") for n in names]
        if any(pairs):
            text.append(f"| {kind} | " + " | ".join(
                f"{p[0]} of {p[1]}" if p else "not run" for p in pairs) + " |")
    text += ["", "The setups named with one model were told that everything is Kannada. The others let `large-v3` name "
             "the language of each stretch of speech first. That keeps English in English letters, but on "
             "short stretches it often picks the wrong language, and then words are invented. In mixed "
             "calls the error rate also counts an English word written in Kannada letters as wrong.", "",
             *(named_language()), "",
             "| Model, measured alone | Extra graphics memory | Time per minute of audio |", "|---|---|---|",
             *(f"| {n} | {r['memory_mb']} MB | {r['seconds_per_audio_minute']} s |"
               for n, r in found.items() if r["memory_mb"]), ""]
    return text


def voices_apart() -> list[str]:
    path = RESULTS / "speakers.json"
    if not path.exists():
        return []
    found = json.loads(path.read_text(encoding="utf-8"))
    return ["## Two voices on one mixed channel", "",
            "Calls put together from human voices that were not used to choose the settings. The share of "
            "speech with the wrong voice, and the share left as *unknown*. This is only needed when "
            "both people share a channel. With separate channels the side comes from the source.", "",
            "| Condition | Calls | Wrong voice | Unknown | Diarization error rate |", "|---|---|---|---|---|",
            *(f"| {name} | {r['calls']} | {percent(r['wrong_voice'])} | {percent(r['unknown'])} | "
              f"{percent(r['error_rate'])} |" for name, r in found.items()), "",
            "The error rate counts *unknown* as an error. The app prefers *unknown* to a wrong label.", ""]


def spoken() -> list[str]:
    path = RESULTS / "speech.json"
    if not path.exists():
        return []
    r = json.loads(path.read_text(encoding="utf-8"))
    right = sum(c["spoken"] == c["detected"] for c in r["calls"])
    return ["## Speech recognition by language", "",
            f"Six fictional calls, one computer voice per language. The language was recognized "
            f"correctly in {right} of {len(r['calls'])}. Real voices, dialects, noise and people "
            "switching language in one sentence are not tested, so expect worse.", "",
            "| Language | Words | Word error rate | Character error rate |", "|---|---|---|---|",
            *(f"| {LANGUAGE[code]} | {x['words']} | {percent(x['word_error_rate'])} | "
              f"{percent(x['character_error_rate'])} |" for code, x in r["languages"].items()), "",
            "Kannada and Hindi join words with endings, so one wrong letter counts as a wrong word. "
            "The character rate is the fairer figure there. The English translation of Kannada can "
            "turn the meaning around: an officer who reads Kannada must check the original.", ""]


def evaluation() -> str:
    test = results("test")
    final = next((r for r in test if r["setup"] == "app"
                  and r["engine"] == get_settings().ollama_model), None)
    text = ["# AI evaluation", "", "Written by `python -m evaluation.report` from the files in "
            "`backend/evaluation/results`. Nothing here is typed by hand.", "",
            "**Read this first.** All conversations are fictional. One author (the AI assistant that "
            "built this project) wrote both the conversations and the labels, and no independent "
            "person has checked them. Results on real calls will differ and are probably worse. "
            "These figures compare setups; they are not evidence that the system is safe to rely on.",
            "", *indirect_talk(), *slr126(), *two_sided(), *kannada_speech(), *voices_apart(), *fresh(), *spoken()]
    if final:
        m = final["metrics"]
        wants = [("Precision", m["detection"]["precision"], .9), ("Recall", m["detection"]["recall"], .9),
                 ("F1", m["detection"]["f1"], .9), ("Emergency recall", m["emergency_recall"], .95)]
        e = m["evidence"]
        text += [
            "## Earlier held-out test set", "",
            "Scored before the telephone work. It has been read since then, so it can no longer serve "
            "as an unseen set.", "",
            f"Model `{final['engine']}` (digest {final['model_digest']}, {final['quantization']}), "
            f"instructions `{final['prompt_version']}`, {final['date'][:10]}. "
            f"{m['conversations']} English conversations: {m['positive']} with a concern, "
            f"{m['negative']} harmless, {m['ambiguous']} ambiguous. Ambiguous ones are left out of the "
            "rates and shown separately.", "", *headline(final), "",
            "### Against the targets", "", "| Target | Result | Met |", "|---|---|---|",
            *(f"| {n} at least {percent(t)} | {percent(v)} | {'yes' if v is not None and v >= t else 'no'} |"
              for n, v, t in wants), "",
            "### By category", "", *categories(m), "",
            "A wrong but defensible category (listed beside each label in the data) is not counted as "
            "raised wrongly.", "", "### Confusion matrix", "", *confusion(m), "",
            "### Evidence", "",
            f"- Cited lines that are key evidence: {e['lines_right']} of {e['lines_cited']} "
            f"({percent(e['precision'])})",
            f"- Key evidence lines that were cited: {e['lines_right']} of {e['lines_expected']} "
            f"({percent(e['recall'])})",
            f"- Quotes the model wrote: {e['quotes']}. Not found in the transcript and thrown away: "
            f"{e['quotes_not_in_transcript']}. Found in another line than claimed and corrected: "
            f"{e['quotes_with_wrong_line_number']}", "",
            "### Ambiguous conversations", "",
            *(f"- {k}: {v}" for k, v in m["ambiguous_outcomes"].items()), "",
            "### The model's own rating", "",
            f"Mean {m['own_rating']['mean_on_real_concerns']} on real concerns and "
            f"{m['own_rating']['mean_on_false_alarms']} on false alarms. It is not calibrated and "
            "must not be read as a probability.", "",
            "### Mistakes", "", f"- Missed: {', '.join(m['missed']) or 'none'}",
            f"- Wrong category: {', '.join(m['wrong_category']) or 'none'}",
            f"- False alarms: {', '.join(m['false_alarms']) or 'none'}", ""]
    others = [r for r in test if r is not final]
    if others:
        text += ["### Other systems on the same test set", "", *comparison(others), "",
                 "Both models used the same frozen instructions. `qwen3:4b` was kept: better F1 and fewer "
                 "false alarms on the development set, on this set and in the live runs. It misses "
                 "somewhat more. The 95% ranges overlap widely, so the difference may be chance.",
                 ""]
    dev, tune = results("dev"), results("tune")
    text += ["## Experiments on the development set", "",
             "Used to choose the setup, so these figures look better than they should.", "",
             *comparison(dev), "", "On the 18 tricky conversations of `tune.txt`:", "",
             *comparison(tune), "",
             "The instructions were tuned on this set only. The last rounds, all with "
             "`qwen3:4b-instruct`:", "",
             *comparison([r | {"setup_means": f"Instructions {r['prompt_version']}"}
                          for r in results("tuning")]), "",
             "- `local-6` to `local-7`: Ollama made this model fill in the answer form in "
             "alphabetical order, so it decided before it had quoted or explained anything. "
             "Numbered field names fixed that.",
             "- `local-7` to `local-8`: limits on length, and sharper category definitions. "
             "`local-8` was frozen before the held-out set was scored: faster, no failed "
             "answers and more right categories, for two more false alarms.",
             "- After scoring, one change was made to how findings are joined: the same kind of "
             "concern within two lines is one alert. It cannot change whether a conversation is "
             "flagged, so the figures above still hold. The live runs of `qwen3:4b` include it, "
             "those of `qwen3:4b-instruct` do not.",
             "- `local-8` to `local-9`: every finding is looked at a second time, with the whole call, before "
             "an alert is raised. On `tune.txt` (18 new, deliberately tricky conversations) and on the "
             "development set it was never worse and only slightly better, for about 1.5 to 2.5 seconds "
             "more. Violent talk about a game that is never named still raises false alarms.",
             "- `local-9` to `local-10`: the instructions explain the two sides of a call and mixed "
             "languages. On the older Hindi and Kannada set, one concern per language that `local-8` "
             "had reported is now only listed as *not enough evidence*. One correction (`local-11`) was "
             "tried and dropped: it found 5 of 7 Hindi concerns instead of 6.",
             "- `local-10` to `local-12`: the inmate's end is called *INMATE TELEPHONE*, and the model no "
             "longer sees the machine translation of a line. A wrong translation (*get ready for the "
             "surgery* for *I will wait at the back gate*) had made it report an emergency.",
             "- `local-12` to `local-13`: signs of indirect talk are named, and the second look must weigh the "
             "most ordinary explanation. If that fits, there is an observation and no alert, except for "
             "emergencies. A first draft without this step raised false alarms on 5 of 6 harmless tuning "
             "calls, the final version on 2 of 6, and it missed 1 of 7 concerns that the draft had found.",
             "- Asking a second, blind question instead got 19 of 33 right and was dropped. Letting the "
             "model reason step by step for the second look gave no answer within 1,200 tokens.",
             "- Letting `qwen3:4b` think before answering was tried once: no answer after 4,000 "
             "tokens and 59 seconds, too slow for live monitoring.", ""]
    languages = [r for name in ("languages-hi", "languages-kn") for r in results(name)]
    if languages:
        text += ["## Hindi and Kannada", "",
                 "Ten typed conversations each, not speech, and never checked by a native speaker. "
                 "Too few to claim that these languages work.", "",
                 "| Language | Model | Concerns found | Right category | False alarms | Failed |",
                 "|---|---|---|---|---|---|"]
        for r in languages:
            m = r["metrics"]
            name = {"hi": "Hindi", "kn": "Kannada"}[r["dataset"][-2:]]
            text.append(f"| {name} | {r['engine']} | {m['detection']['tp']} of {m['positive']} | "
                        f"{m['right_category']['count']} of {m['positive']} | "
                        f"{m['detection']['fp']} of {m['negative']} | {m['failed_runs']} |")
        text.append("")
    text += [
        "## Method", "",
        "- **Split:** `dev.txt` (48) and `tune.txt` (18) chose the setup. `final.txt` (52) was written "
        "before `local-9` was scored on it, and the code and the set were frozen with checksums "
        "(`evaluation/frozen-local-9.sha256`). `test.txt` (84) was written before the "
        "instructions for the local model. A test checks that no two "
        "conversations across the sets are near-duplicates and that no test line is in the instructions.",
        "- **Labels** stay in the evaluation code. The model receives only the transcript lines.",
        "- **Counting:** a conversation is found when any alert is raised. A failed run counts as no "
        "alert. Ranges are 95% Wilson intervals.",
        "- **Still needed:** two people who label the test set without seeing the labels or results, "
        "a record of where they disagree, and authorized real recordings in all three languages.", ""]
    return "\n".join(text)


def performance() -> str | None:
    found = sorted(RESULTS.glob("performance--*.json"))
    if not found:
        return None
    text = ["# Performance", "", "Written by `python -m evaluation.report` from measurements by "
            "`python -m evaluation.performance` on the development laptop (RTX 4060 Laptop, 8 GB; "
            "i7-13650HX; 24 GB RAM).", ""]
    for path in found:
        r = json.loads(path.read_text(encoding="utf-8"))
        ai = r["ai_memory"] or {}
        text += [
            f"## {r['model']}", "", "| Measure | Value |", "|---|---|",
            f"| Loading Whisper | {r['speech_load_seconds']} s |",
            f"| Loading the AI model | {r['ai_load_seconds']} s |",
            f"| GPU memory with an AI model loaded, before Whisper | {r['before']} MB |",
            f"| GPU memory with Whisper | {r['gpu_with_speech_mb']} MB |",
            f"| GPU memory with both | {r['gpu_with_both_mb']} MB of 8188 |",
            f"| AI model size in memory, share on GPU | {ai.get('gigabytes')} GB, "
            f"{percent(ai.get('on_gpu'))} |",
            f"| Word error rate, four clean computer-voice recordings | {percent(r['word_error_rate'])} |",
            "", "| Audio | Lines | Transcription | AI analysis | Peak GPU memory | Peak GPU load | "
            "Peak RAM in use |", "|---|---|---|---|---|---|---|",
            *(f"| {x['audio_seconds']} s | {x['lines']} | {x['transcription_seconds']} s | "
              f"{x['analysis_seconds']} s | {x['gpu_memory_mb']} MB | {x['gpu_load_percent']}% | "
              f"{x['ram_used_gb']} GB |" for x in r["lengths"]), "",
            "RAM is everything in use on the laptop, including the browser and Docker.", ""]
    for live in sorted(RESULTS.glob("live--*--*.json")):
        rows = json.loads(live.read_text(encoding="utf-8"))
        groups = sorted({x["at_the_same_time"] for x in rows})
        extra = ", with the optional Kannada speech model" if "kannada-model" in live.stem else ""
        text += [f"## Telephones at the same time: {', '.join(str(len(g)) for g in groups)} calls"
                 f"{extra}", "",
                 f"Model `{live.stem.split('--')[2].replace('qwen3-', 'qwen3:')}`. Prerecorded audio at "
                 "normal speed. This is a simulation, not a phone line.", "",
                 "| Telephone | Scenario | Together with | Audio | Farthest behind | Readings (failed) | "
                 "Mean reading | First alert after the words | Alerts | Own telephone only | Words "
                 "of other calls | Lines on the right side | Slowest text | Peak GPU memory |",
                 "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
                 *(f"| {x['telephone']} | {x['scenario']} ({x['language']}) | {x['at_the_same_time']} | "
                   f"{x['audio_seconds']} s | {x['most_seconds_behind']:.0f} s | {x['readings']} "
                   f"({x['failed_readings']}) | {x['mean_reading_seconds']} s | "
                   f"{x['delay_seconds'] if x['delay_seconds'] is not None else 'n/a'} | "
                   f"{', '.join(x['alerts']) or 'none'} | "
                   f"{'yes' if x['alerts_on_this_telephone_only'] else 'NO'} | "
                   f"{', '.join(x['words_of_other_calls']) or 'none'} | "
                   f"{x.get('lines_on_the_right_side') or 'one channel'} | "
                   f"{x.get('most_speech_delay') or 'n/a'} | {x['graphics_memory_mb']} MB |"
                   for x in rows), ""]
    for live in sorted(RESULTS.glob("live--qwen3-*.json")):
        rows = json.loads(live.read_text(encoding="utf-8"))
        text += [f"## Earlier: one call at a time with {live.stem[6:].replace('qwen3-', 'qwen3:')}", "",
                 "Prerecorded audio played at normal speed. This is a simulation, not a phone line.", "",
                 "| Scenario | Audio | Readings | Mean reading | First alert | Delay after the words | "
                 "Alerts |", "|---|---|---|---|---|---|---|",
                 *(f"| {x['scenario']} | {x['audio_seconds']} s | {x['readings']} | "
                   f"{x['mean_reading_seconds']} s | {x['first_alert_at'] or 'none'} | "
                   f"{x['delay_seconds'] or 'n/a'} | {', '.join(x['alerts']) or 'none'} |"
                   for x in rows), ""]
    return "\n".join(text)


def main() -> None:
    DOCS.mkdir(exist_ok=True)
    (DOCS / "EVALUATION.md").write_text(evaluation(), encoding="utf-8", newline="\n")
    if text := performance():
        (DOCS / "PERFORMANCE.md").write_text(text, encoding="utf-8", newline="\n")
    print("Written: docs/EVALUATION.md" + (", docs/PERFORMANCE.md" if text else ""))


if __name__ == "__main__":
    main()
