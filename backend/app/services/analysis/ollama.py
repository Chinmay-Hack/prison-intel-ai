"""Contextual analysis with a language model on this computer, through Ollama.

Nothing leaves the computer: only a local address is accepted, and Ollama's cloud models are
refused. A request that fails raises AnalysisUnavailable. It is never answered by anything else.
"""

import json
import logging
import ssl
import time
from dataclasses import dataclass
from functools import lru_cache

import httpx
from pydantic import ValidationError

from app.core.config import get_settings
from app.models import Category, Priority, Side
from app.services import gpu
from app.services.languages import written_in
from app.services.analysis import context, evidence, prompts
from app.services.analysis.schema import (
    AnalysisResult, AnalysisUnavailable, Considered, Finding, Line, Reported, Unclear,
)

logger = logging.getLogger("uvicorn.error")

MAX_ANSWER_TOKENS = 1400
MARGIN_TOKENS = 250
CHECK_TOKENS = 700
AROUND = 40  # lines before and after a finding that the second look sees
QUICK_SECONDS = 3
FIRST_LOAD_SECONDS = 300  # the graphics driver prepares its code once, which takes minutes


@dataclass(frozen=True)
class Installed:
    digest: str
    quantization: str
    parameters: str


@lru_cache
def _certificates() -> ssl.SSLContext:
    """Loading these takes half a second, so it is done once."""
    return ssl.create_default_context()


def _client(timeout: float) -> httpx.Client:
    # Windows tries "localhost" as IPv6 first, which costs two seconds on every request.
    address = get_settings().ollama_base_url.replace("//localhost", "//127.0.0.1", 1)
    # trust_env=False: a proxy setting must never carry a conversation off this computer.
    return httpx.Client(
        base_url=address, trust_env=False, verify=_certificates(),
        timeout=httpx.Timeout(timeout, connect=QUICK_SECONDS),
    )


def _call(method: str, path: str, timeout: float, body: dict | None = None) -> dict:
    """One request, with every way it can fail turned into a sentence an officer may read."""
    model = get_settings().ollama_model
    try:
        with _client(timeout) as client:
            reply = client.request(method, path, json=body)
        if reply.status_code == 404:
            raise AnalysisUnavailable(
                f"The AI model {model} is not installed. Run \"ollama pull {model}\"."
            )
        if reply.status_code >= 400:
            logger.warning("Ollama answered %s: %s", reply.status_code, reply.text[:300])
            if "memory" in reply.text.lower():
                raise AnalysisUnavailable("The AI model did not fit into this computer's memory.")
            raise AnalysisUnavailable(f"Ollama returned an error ({reply.status_code}).")
        return reply.json()
    except httpx.TimeoutException as error:
        raise AnalysisUnavailable("The AI model did not answer in time.") from error
    except httpx.TransportError as error:
        raise AnalysisUnavailable("Ollama is not running on this computer.") from error
    except ValueError as error:
        raise AnalysisUnavailable("Ollama sent an answer that could not be read.") from error


def is_running() -> bool:
    try:
        _call("GET", "/api/version", QUICK_SECONDS)
    except AnalysisUnavailable:
        return False
    return True


def installed() -> Installed:
    """The configured model as stored on disk, or an explanation of why it cannot be used."""
    wanted = get_settings().ollama_model
    names = {wanted, f"{wanted}:latest"}
    for model in _call("GET", "/api/tags", QUICK_SECONDS).get("models", []):
        if model.get("name") in names:
            details = model.get("details") or {}
            return Installed(
                model.get("digest", "")[:12], details.get("quantization_level", ""),
                details.get("parameter_size", ""),
            )
    raise AnalysisUnavailable(
        f"The AI model {wanted} is not installed. Run \"ollama pull {wanted}\"."
    )


def memory() -> dict | None:
    """How much memory the loaded model uses, and which share of it is on the GPU."""
    try:
        for model in _call("GET", "/api/ps", QUICK_SECONDS).get("models", []):
            if model.get("name") == get_settings().ollama_model and model.get("size"):
                return {
                    "gigabytes": round(model["size"] / 1024**3, 1),
                    "on_gpu": round(model.get("size_vram", 0) / model["size"], 2),
                }
    except AnalysisUnavailable:
        pass
    return None


def _options(**changes) -> dict:
    settings = get_settings()
    options = {
        "temperature": 0, "seed": 7, "num_ctx": settings.ollama_context_tokens,
        "num_predict": MAX_ANSWER_TOKENS, **changes,
    }
    if settings.ollama_gpu_layers is not None:
        options["num_gpu"] = settings.ollama_gpu_layers
    return options


def _chat(messages: list[dict], think: bool, options: dict, answer: dict | None = None,
          timeout: float | None = None) -> dict:
    settings = get_settings()
    body = {
        "model": settings.ollama_model, "messages": messages, "stream": False, "think": think,
        "keep_alive": settings.ollama_keep_alive, "options": options,
    }
    if answer:
        body["format"] = answer
    # Waiting here keeps the wait out of the model's time limit.
    with gpu.language.turn():
        return _call("POST", "/api/chat", timeout or settings.ollama_timeout_seconds, body)


def check() -> None:
    """Load the model and let it say one word. No conversation is sent."""
    installed()
    _chat([{"role": "user", "content": "Reply with the word ready."}], False,
          _options(num_predict=4), timeout=FIRST_LOAD_SECONDS)


# --- One analysis ---------------------------------------------------------------------------

def _clock(seconds: float) -> str:
    return f"{int(seconds) // 60:02d}:{int(seconds) % 60:02d}"


SPEAKERS = {
    Side.PRISON: "INMATE TELEPHONE", Side.VISITOR: "OUTSIDE CALLER", Side.SPEAKER_1: "SPEAKER 1",
    Side.SPEAKER_2: "SPEAKER 2", Side.UNKNOWN: "UNKNOWN SPEAKER",
}


def _languages(lines: list[Line], main: str | None) -> str:
    found = written_in(" ".join(line.text for line in lines))
    return " mixed with ".join(found) if len(found) > 1 else main or "unknown"


def _transcript(lines: list[Line]) -> str:
    # Without the machine translation: it is often wrong, and a wrong one misled the model.
    rows = []
    for line in lines:
        text = " ".join(line.text.split())
        speaker = f"{SPEAKERS.get(line.speaker, line.speaker)}: " if line.speaker else ""
        rows.append(f"[{line.number}] {_clock(line.start)} {speaker}{text}")
    return "\n".join(rows)


def request_text(
    lines: list[Line], language: str | None, reported: list[Reported], ongoing: bool, earlier: str
) -> str:
    """The transcript comes first and only ever grows, so Ollama can reuse what it already read."""
    text = [f"Transcript, language {_languages(lines, language)}:", _transcript(lines), ""]
    if earlier:
        text.append(f"Before these lines: {earlier}")
    if reported:
        known = "; ".join(
            f"{r.category.value} in lines {', '.join(map(str, r.lines))}" for r in reported
        )
        text.append(f"Already reported, include it again only if it still holds: {known}.")
    text.append(
        "The call is still going on. Report only what these lines already support."
        if ongoing else "The conversation is over."
    )
    text.append("Analyze it now.")
    return "\n".join(text)


def _quoted(quotes: list[prompts.Quote], lines: list[Line], tally: dict) -> list[int]:
    found = set()
    for item in quotes:
        tally["quotes"] += 1
        number = evidence.locate(item.quote, item.line, lines)
        if number is None:
            tally["quotes_invented"] += 1
        else:
            tally["quotes_moved"] += number != item.line
            found.add(number)
    return sorted(found)


def _open_questions(text: str) -> list[str]:
    text = text.strip()
    return [text] if text and text.lower().rstrip(".") not in {"none", "n/a", "no", "low"} else []


NOT_UNDERSTOOD = (
    "The AI model was not sure that it understood the wording. Somebody who speaks the language "
    "should read or hear the original."
)


def _doubts(item) -> list[str]:
    return [NOT_UNDERSTOOD] if getattr(item, "wording", None) == "not_sure" else []


def to_result(answer, lines: list[Line], tally: dict) -> AnalysisResult:
    """The model's answer in our own terms, holding only passages that were really said."""
    findings, unclear, considered = [], [], []
    passages = answer.alerts if isinstance(answer, prompts.SimpleAnswer) else answer.passages
    for item in passages:
        simple = isinstance(item, prompts.ModelAlert)
        verdict = "alert" if simple else item.verdict
        meaning = item.contextual_explanation if simple else item.meaning
        if (verdict == "alert" and not simple and item.setting == "routine_or_permitted"
                and item.category == Category.PROHIBITED_ACTIVITY):
            verdict = "unclear"  # the model contradicts itself: a kitchen knife that is just that
        numbers = _quoted(item.evidence, lines, tally)
        if not numbers:
            tally["passages_without_evidence"] += 1
        elif verdict == "alert":
            findings.append(Finding(
                category=item.category, priority=item.severity, lines=numbers,
                reasoning=meaning, confidence=item.confidence,
                uncertainties=_doubts(item) + (_open_questions(item.uncertainty)
                                               or ["Intent and circumstances need an officer's check."]),
                signs=[] if simple else list(dict.fromkeys(item.signs)),
            ))
        elif verdict == "unclear":
            unclear.append(Unclear(
                category=item.category, lines=numbers, reason=" ".join([item.uncertainty or meaning, *_doubts(item)]),
                signs=[] if simple else list(dict.fromkeys(item.signs)),
            ))
        else:
            considered.append(Considered(lines=numbers, reason=meaning))
    return AnalysisResult(
        summary=answer.summary, findings=findings, considered=considered, unclear=unclear
    )


def _read(recipe: prompts.Recipe, text: str, lines: list[Line], tally: dict) -> AnalysisResult:
    messages = [{"role": "system", "content": recipe.system}, {"role": "user", "content": text}]
    changes = {"num_predict": MAX_ANSWER_TOKENS * 2} if recipe.think else {}
    problem = None
    for attempt in range(2):
        # The same settings would give the same broken answer again.
        retry = {"temperature": 0.4, "seed": 11} if attempt else {}
        reply = _chat(messages, recipe.think, _options(**changes, **retry),
                      recipe.answer.model_json_schema())
        tally["requests"] += 1
        tally["prompt_tokens"] += reply.get("prompt_eval_count") or 0
        tally["answer_tokens"] += reply.get("eval_count") or 0
        tally["load_seconds"] += (reply.get("load_duration") or 0) / 1e9
        content = (reply.get("message") or {}).get("content") or ""
        if reply.get("done_reason") == "length":
            problem = "The AI model's answer was cut off."
            continue
        try:
            return to_result(recipe.answer.model_validate(json.loads(content)), lines, tally)
        except (ValueError, ValidationError) as error:
            logger.warning("The local model broke the agreed format: %s", type(error).__name__)
            problem = "The AI model's answer did not match the required format."
    raise AnalysisUnavailable(problem)


def analyze(
    lines: list[Line], language: str | None, reported: list[Reported] = [], ongoing: bool = False,
    memory: context.Memory | None = None, recipe: prompts.Recipe = prompts.DEFAULT,
) -> tuple[AnalysisResult, dict]:
    """Return the result and what it took to get it."""
    settings = get_settings()
    memory = memory or context.Memory()
    tally = dict.fromkeys((
        "requests", "prompt_tokens", "answer_tokens", "load_seconds", "quotes",
        "quotes_invented", "quotes_moved", "passages_without_evidence",
    ), 0)
    budget = (
        settings.ollama_context_tokens - context.tokens(recipe.system)
        - MAX_ANSWER_TOKENS * (2 if recipe.think else 1) - MARGIN_TOKENS
    )
    ranges = context.parts(lines, min(budget, settings.ollama_part_tokens))
    began = time.perf_counter()
    results: list[AnalysisResult] = []
    for number, (start, end) in enumerate(ranges):
        result = memory.done.get((start, end))
        if result is None:
            window = lines[start:end]
            shown = {line.number for line in window}
            text = request_text(
                window, language, [r for r in reported if shown & set(r.lines)],
                ongoing and number == len(ranges) - 1,
                " ".join(earlier.summary for earlier in results[-3:]),
            )
            result = _read(recipe, text, window, tally)
            if number < len(ranges) - 1:
                memory.done[start, end] = result
        results.append(result)
    result = merge(results)
    if recipe.check and result.findings:
        result = _second_look(result, lines, language, reported, ongoing, tally)
    tally |= {"parts": len(ranges), "load_seconds": round(tally["load_seconds"], 2),
              "seconds": round(time.perf_counter() - began, 2)}
    return result, tally


# These four are easily taken for each other. The other three are not changed by the second look.
CLOSE = {Category.THREATENING_STATEMENT, Category.ABUSIVE_LANGUAGE,
         Category.INTIMIDATION_COERCION, Category.PLANNED_VIOLENCE}


def _said_openly(finding: Finding, item: prompts.CheckedPassage) -> bool:
    """A threat, attack or escape that no ordinary explanation fits. It must not wait until the call
    is over, even when the model would like to hear more. A thing somebody mentions can wait."""
    return (finding.category != Category.PROHIBITED_ACTIVITY
            and item.fits == "no" and item.holds == "yes")


def _second_look(result: AnalysisResult, lines: list[Line], language: str | None,
                 reported: list[Reported], ongoing: bool, tally: dict) -> AnalysisResult:
    """Ask about each new finding once more. When this fails, every finding stays.

    An ordinary explanation that fits speaks against a finding only where an ordinary thing can be
    meant: a parcel, a price, a kitchen knife. For threats, attacks and the other kinds, the model
    often repeats the threat itself as its "ordinary explanation" and says that it fits. That once
    dropped "We are planning to attack someone".
    """
    fresh = [
        f for f in result.findings
        if not any(r.category == f.category and evidence.near(r.lines, f.lines) for r in reported)
    ]
    if not fresh:
        return result
    first = max(0, min(min(f.lines) for f in fresh) - AROUND)
    last = max(max(f.lines) for f in fresh) + AROUND
    shown = [line for line in lines if first <= line.number <= last]
    marked = "\n".join(
        f"{n}. lines {', '.join(map(str, f.lines))}, marked as {f.category.value}"
        for n, f in enumerate(fresh, start=1)
    )
    text = "\n".join([
        f"Transcript, language {_languages(shown, language)}:", _transcript(shown), "",
        f"Marked passages:\n{marked}",
        "The call is still going on, so more may follow." if ongoing else "The conversation is over.",
    ])
    try:
        reply = _chat(
            [{"role": "system", "content": prompts.CHECK}, {"role": "user", "content": text}],
            False, _options(num_predict=CHECK_TOKENS), prompts.CheckAnswer.model_json_schema(),
        )
        tally["requests"] += 1
        tally["prompt_tokens"] += reply.get("prompt_eval_count") or 0
        tally["answer_tokens"] += reply.get("eval_count") or 0
        answer = prompts.CheckAnswer.model_validate_json((reply.get("message") or {})["content"])
    except (AnalysisUnavailable, ValueError, KeyError) as error:
        logger.warning("The second look failed, all findings are kept: %s", type(error).__name__)
        return result

    checked = {item.number: item for item in answer.passages}
    findings, considered, unclear = [], list(result.considered), list(result.unclear)
    for finding in result.findings:
        item = checked.get(fresh.index(finding) + 1) if finding in fresh else None
        if item is None:
            findings.append(finding)
        elif item.kind in prompts.NOT_REAL and item.holds == "no":
            considered.append(Considered(
                lines=finding.lines, reason=f"Second look: {answer.topic} {item.harm}".strip()))
        elif (ongoing and item.kind == "too_little_to_tell" and not _said_openly(finding, item)
              and finding.category != Category.EMERGENCY_DISTRESS):
            unclear.append(Unclear(category=finding.category, lines=finding.lines,
                                   reason="More of the call is needed to judge this.",
                                   signs=finding.signs))
        elif item.fits == "yes" and finding.category == Category.PROHIBITED_ACTIVITY:
            unclear.append(Unclear(
                category=finding.category, lines=finding.lines, signs=finding.signs,
                reason=f"An ordinary explanation also fits: {item.ordinary}".strip()))
        elif {finding.category, item.category} <= CLOSE:
            findings.append(finding.model_copy(update={"category": item.category}))
        else:
            findings.append(finding)
    return merge([AnalysisResult(
        summary=result.summary, findings=findings, considered=considered, unclear=unclear)])


def merge(results: list[AnalysisResult]) -> AnalysisResult:
    """Keep a concern once, with all its lines. The model may report it twice in one answer, and
    the parts of a long conversation overlap."""
    findings: list[Finding] = []
    for finding in (f for result in results for f in result.findings):
        same = next((i for i, known in enumerate(findings) if known.category == finding.category
                     and evidence.near(known.lines, finding.lines)), None)
        if same is None:
            findings.append(finding)
        else:
            findings[same] = finding.model_copy(
                update={"lines": sorted({*findings[same].lines, *finding.lines}),
                        "signs": list(dict.fromkeys([*findings[same].signs, *finding.signs])),
                        "priority": max(findings[same].priority, finding.priority,
                                        key=list(Priority).index)}
            )
    return AnalysisResult(
        summary=" ".join(result.summary for result in results), findings=findings,
        considered=[item for result in results for item in result.considered],
        unclear=[item for result in results for item in result.unclear],
    )
