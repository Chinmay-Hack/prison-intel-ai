"""Run the chosen engine, and check its answer before anything else uses it.

When the engine fails, the analysis has failed. Nothing takes its place: the only thing that
works without the model is the fixed list of emergency phrases, and it is always labelled.
"""

import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from app.core.config import get_settings
from app.db import utcnow
from app.services.analysis import ollama, prompts, rules, safeguard
from app.services.analysis.context import Memory
from app.services.analysis.schema import (
    REVIEW_ADVICE, AnalysisResult, AnalysisUnavailable, Finding, Line, Reported,
)

__all__ = [
    "Analysis", "Connection", "Finding", "Line", "Memory", "NOT_AI", "RULES_ENGINE", "Reported",
    "SAFEGUARD_ENGINE", "analyze", "check_connection", "connection", "emergencies", "model_name",
    "provider",
]

logger = logging.getLogger("uvicorn.error")
RULES_ENGINE = rules.ENGINE
SAFEGUARD_ENGINE = safeguard.ENGINE
NOT_AI = {RULES_ENGINE, SAFEGUARD_ENGINE}
PING_SECONDS = 5  # how long an answer to "is Ollama running" stays good


@dataclass(frozen=True)
class Analysis:
    result: AnalysisResult
    engine: str
    note: str | None
    seconds: float
    status: Literal["completed", "failed"] = "completed"
    prompt_version: str | None = None
    details: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Connection:
    """What is known about the engine right now. Only a real answer counts as working."""

    state: Literal["not_configured", "unchecked", "working", "failing"]
    detail: str
    checked_at: datetime | None = None


_lock = threading.Lock()
_latest: Connection | None = None
_pinged: tuple[float, bool] = (0.0, True)


def provider() -> Literal["ollama", "claude", "rules"]:
    return get_settings().ai_provider


def model_name() -> str | None:
    settings = get_settings()
    return {"ollama": settings.ollama_model, "claude": settings.claude_model}.get(provider())


def _cloud():
    # Imported only when somebody chose it, so the local system does not depend on it.
    from app.services.analysis import claude

    return claude


def _remember(state: Literal["working", "failing"], detail: str) -> None:
    global _latest, _pinged
    with _lock:
        _latest = Connection(state, detail, utcnow())
        _pinged = (time.monotonic(), True)


def _still_running() -> bool:
    global _pinged
    at, running = _pinged
    if time.monotonic() - at > PING_SECONDS:
        running = ollama.is_running()
        _pinged = (time.monotonic(), running)
    return running


def connection() -> Connection:
    if provider() == "rules":
        return Connection("not_configured", "AI is switched off. Development rules are in use.")
    if provider() == "ollama" and _latest and _latest.state == "working" and not _still_running():
        return Connection("failing", "Ollama is not running on this computer.", utcnow())
    return _latest or Connection("unchecked", f"{model_name()} has not answered yet.")


def check_connection() -> Connection:
    """Ask for a sign of life without sending any conversation."""
    if provider() != "rules":
        try:
            (ollama if provider() == "ollama" else _cloud()).check()
        except AnalysisUnavailable as error:
            _remember("failing", str(error))
        else:
            _remember("working", f"{model_name()} answered.")
    return connection()


def emergencies(lines: list[Line]) -> list[Finding]:
    """Fixed emergency phrases. They work without any model."""
    result, _ = checked(
        AnalysisResult(summary="", findings=safeguard.check(lines), considered=[]), len(lines)
    )
    return result.findings


def checked(result: AnalysisResult, line_count: int) -> tuple[AnalysisResult, int]:
    """Keep only findings that point at real lines. Returns how many were discarded."""

    def real(numbers: list[int]) -> list[int]:
        return sorted({n for n in numbers if 0 <= n < line_count})

    findings, seen = [], set()
    for finding in result.findings:
        lines = real(finding.lines)
        key = (finding.category, tuple(lines))
        if lines and finding.reasoning.strip() and key not in seen:
            seen.add(key)
            advice = finding.recommended_review.strip() or REVIEW_ADVICE[finding.category]
            findings.append(
                finding.model_copy(update={"lines": lines, "recommended_review": advice})
            )

    def pointing_somewhere(items: list) -> list:
        return [
            item.model_copy(update={"lines": lines})
            for item in items if (lines := real(item.lines))
        ]

    clean = result.model_copy(update={
        "findings": findings, "considered": pointing_somewhere(result.considered),
        "unclear": pointing_somewhere(result.unclear),
    })
    return clean, len(result.findings) - len(findings)


def analyze(
    lines: list[Line], language: str | None, *, reported: list[Reported] = [],
    ongoing: bool = False, memory: Memory | None = None,
) -> Analysis:
    """Read the whole conversation so far. `ongoing` means more of it is still to come."""
    started = time.perf_counter()
    notes, details, version = [], {}, None
    if not lines:
        result, engine = AnalysisResult(summary="", findings=[], considered=[]), "none"
        notes.append("No speech was found, so there was nothing to analyze.")
    elif provider() == "rules":
        result, engine = rules.analyze(lines, language)
        if language != "en" and not any(line.english for line in lines):
            notes.append("The development rules read English only and no translation was available.")
    else:
        try:
            if provider() == "ollama":
                version = prompts.PROMPT_VERSION
                result, details = ollama.analyze(lines, language, reported, ongoing, memory)
                engine = model_name()
            else:
                result, engine = _cloud().analyze(lines, language, reported, ongoing)
        except AnalysisUnavailable as error:
            _remember("failing", str(error))
            return Analysis(
                AnalysisResult(summary="", findings=[], considered=[]), model_name(),
                f"{error} The AI analysis did not run.", time.perf_counter() - started,
                status="failed", prompt_version=version,
            )
        _remember("working", f"{model_name()} answered the latest request.")

    result, discarded = checked(result, len(lines))
    discarded += details.get("passages_without_evidence", 0)
    if discarded:
        logger.warning("Discarded %d findings without valid evidence from %s", discarded, engine)
        notes.append(f"{discarded} finding(s) were discarded because they cited no real line.")
    return Analysis(result, engine, " ".join(notes) or None, time.perf_counter() - started,
                    prompt_version=version, details=details)
