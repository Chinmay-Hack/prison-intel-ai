"""From a finding to an alert: exact evidence, where it came from, and one alert per concern."""

import uuid
from dataclasses import dataclass

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.db import hold, utcnow
from app.models import (
    ActionType, Alert, AlertAssessment, AlertStatus, ConversationAnalysis, IncidentAction, Priority,
    Recording,
)
from app.services import analysis, audit, category_policy
from app.services.analysis import evidence

PRIORITIES = list(Priority)
CONTEXT_LINES = 3  # how much of the conversation before the evidence is stored with the alert
WITHDRAWN = (
    "After reading the whole conversation, the analysis no longer reports this passage. "
    "An officer still has to review it."
)
NOT_SHARED = (
    "The AI model read the whole conversation and did not report this passage. The warning from "
    "the fixed emergency phrases stays until an officer has reviewed it."
)


@dataclass(frozen=True)
class Origin:
    """What produced a finding, and how much of the conversation it had to go on."""

    engine: str
    context: str  # "whole", "so_far" or "stopped_early"
    prompt_version: str | None = None

    @property
    def is_ai(self) -> bool:
        return self.engine not in analysis.NOT_AI


def evidence_fields(recording: Recording, lines: list[int]) -> dict:
    """Quote and times come from the stored transcript, never from the engine."""
    quoted = [recording.segments[number] for number in lines]
    translated = [segment.translation for segment in quoted if segment.translation]
    return {
        "evidence": " … ".join(segment.text for segment in quoted),
        "evidence_translation": " … ".join(translated) or None,
        "evidence_lines": lines,
        "speakers": sorted({s.speaker for s in quoted if s.speaker}) or None,
        "context_lines": list(range(max(0, lines[0] - CONTEXT_LINES), lines[0])),
        "start_seconds": quoted[0].start_seconds, "end_seconds": quoted[-1].end_seconds,
    }


def _provenance(recording: Recording, finding: analysis.Finding, origin: Origin) -> dict:
    clear = [s.clarity for n in finding.lines if (s := recording.segments[n]).clarity is not None]
    return {
        "analysis_engine": origin.engine, "prompt_version": origin.prompt_version,
        "model_confidence": finding.confidence, "analyzed_at": utcnow(),
        "context_completeness": origin.context,
        "transcription_clarity": round(sum(clear) / len(clear), 3) if clear else None,
    }


def record(
    db: Session, recording: Recording, finding: analysis.Finding, origin: Origin,
    known: list[Alert], categories: set, session_code: str | None = None,
) -> Alert:
    """Strengthen the alert that already covers this concern, or raise a new one."""
    alert = _same_concern(known, finding, categories)
    if alert:
        _strengthen(db, recording, alert, finding, origin)
        return alert
    alert = _raise(db, recording, finding, origin)
    known.append(alert)
    audit.record(
        db, None, "alert.raised", entity_type="alert", entity_id=alert.code,
        detail={"session": session_code or recording.code, "engine": origin.engine},
    )
    return alert


def known_alerts(db: Session, recording_id: int) -> list[Alert]:
    return list(db.scalars(
        select(Alert).where(Alert.recording_id == recording_id).order_by(Alert.id)
    ))


def _raise(db: Session, recording: Recording, finding: analysis.Finding, origin: Origin) -> Alert:
    now = utcnow()
    priority = category_policy.at_least(db, finding.category, finding.priority)
    alert = Alert(
        code=uuid.uuid4().hex,  # replaced below, once the database has given it a number
        recording_id=recording.id, category=finding.category, priority=priority,
        status=AlertStatus.PENDING,
        **evidence_fields(recording, finding.lines), **_provenance(recording, finding, origin),
        reasoning=finding.reasoning, uncertainties=finding.uncertainties,
        recommended_review=finding.recommended_review or None, signs=finding.signs or None,
        # Always a person's decision, whatever the engine says.
        requires_human_review=True, created_at=now, updated_at=now, is_demo=recording.is_demo,
    )
    db.add(alert)
    db.flush()
    alert.code = f"ALT-{now.year}-{alert.id:04d}"
    note = "Raised for human review"
    if priority != finding.priority:
        note += (f". The analysis said {finding.priority} priority; the administrator's setting for "
                 f"this category makes it {priority}")
    db.add(IncidentAction(
        alert_id=alert.id, action=ActionType.CREATED, note=note, created_at=now,
    ))
    db.flush()
    return alert


def _same_concern(
    known: list[Alert], finding: analysis.Finding, categories: set
) -> Alert | None:
    """The alert that already covers this finding, if there is one."""
    lines = set(finding.lines)
    known = [alert for alert in known if alert.evidence_lines]

    def shares_lines(alert: Alert) -> bool:
        return bool(lines & set(alert.evidence_lines))

    if finding.continues and 0 < finding.continues <= len(known):
        alert = known[finding.continues - 1]
        if alert.category == finding.category or shares_lines(alert):
            return alert
    for alert in known:
        if alert.category == finding.category and evidence.near(alert.evidence_lines, finding.lines):
            return alert
    # The same passage, now understood as a different kind of concern.
    return next(
        (a for a in known if a.category not in categories and shares_lines(a)), None
    )


def _strengthen(
    db: Session, recording: Recording, alert: Alert, finding: analysis.Finding, origin: Origin
) -> None:
    """Add to an alert nobody has touched yet. An alert under review is never rewritten."""
    hold(db, Alert, [alert.code])
    db.refresh(alert)
    reviewed = alert.status != AlertStatus.PENDING or db.scalar(select(exists().where(
        IncidentAction.alert_id == alert.id, IncidentAction.actor_id.is_not(None)
    )))
    was_ai = alert.analysis_engine not in analysis.NOT_AI
    if reviewed or (was_ai and not origin.is_ai):
        return

    lines = sorted({*alert.evidence_lines, *finding.lines})
    priority = max(alert.priority, category_policy.at_least(db, finding.category, finding.priority),
                   key=PRIORITIES.index)
    now_ai = origin.is_ai and not was_ai
    if (lines, priority, finding.category) == (
        alert.evidence_lines, alert.priority, alert.category
    ) and not now_ai:
        return

    changes = []
    if lines != alert.evidence_lines:
        changes.append(f"evidence from {len(alert.evidence_lines)} to {len(lines)} lines")
    if priority != alert.priority:
        changes.append(f"priority from {alert.priority} to {priority}")
    if finding.category != alert.category:
        old, new = (c.replace("_", " ") for c in (alert.category, finding.category))
        changes.append(f"category from {old} to {new}")
    if now_ai:
        changes.append(f"now also read by the AI model {origin.engine}")

    merged = finding.model_copy(update={"lines": lines})
    for field, value in {
        **evidence_fields(recording, lines), **_provenance(recording, merged, origin),
    }.items():
        setattr(alert, field, value)
    alert.priority, alert.category = priority, finding.category
    alert.reasoning, alert.uncertainties = finding.reasoning, finding.uncertainties
    alert.recommended_review = finding.recommended_review
    alert.signs = finding.signs or None
    alert.updated_at = utcnow()
    note = f"The conversation was read again. Changed {', '.join(changes)}."
    db.add(IncidentAction(alert_id=alert.id, action=ActionType.UPDATED, note=note))
    audit.record(db, None, "alert.updated", entity_type="alert", entity_id=alert.code,
                 detail={"changes": ", ".join(changes)})
    db.flush()


def remember(
    db: Session, run: ConversationAnalysis, known: list[Alert], outcome: analysis.Analysis,
    alerts: list[Alert],
) -> None:
    """Write down what this reading says about each alert, if it differs from the reading before.

    This also covers alerts under review, which are never rewritten: the officer sees that the
    assessment has moved on. A failed analysis says nothing about any alert.
    """
    if outcome.status != "completed" or outcome.engine == "none":
        return
    result = outcome.result
    for alert in {a.id: a for a in [*known, *alerts]}.values():
        said = [f for f, target in zip(result.findings, alerts, strict=True) if target is alert]
        if said:
            worst = max(said, key=lambda f: PRIORITIES.index(f.priority))
            now = {"outcome": "concern", "category": worst.category.value,
                   "priority": worst.priority.value,
                   "lines": sorted({n for f in said for n in f.lines}),
                   "signs": sorted({s for f in said for s in f.signs}),
                   "model_confidence": worst.confidence}
        else:
            now = _weighed(alert.evidence_lines, result) or {"outcome": "not_mentioned"}
        earlier = db.scalars(
            select(AlertAssessment).where(AlertAssessment.alert_id == alert.id)
            .order_by(AlertAssessment.id)
        ).all()
        if not earlier and said:
            _add_first_doubts(db, run, alert, now["lines"])
        elif earlier and _same_view(earlier[-1], now):
            continue
        db.add(AlertAssessment(
            alert_id=alert.id, analysis_id=run.id, engine=run.engine,
            prompt_version=run.prompt_version, heard_seconds=run.heard_seconds, **now,
        ))
    db.flush()


def _weighed(lines: list[int] | None, result) -> dict | None:
    """What a reading said about these lines when it raised no alert for them."""
    for outcome, items in (("unclear", result.unclear), ("harmless", result.considered)):
        for item in items:
            if lines and set(lines) & set(item.lines):
                category = getattr(item, "category", None)
                return {"outcome": outcome, "category": category and category.value,
                        "lines": item.lines}
    return None


def explanation(
    assessment: AlertAssessment, alert: Alert, runs: dict[int, ConversationAnalysis]
) -> str | None:
    """The words of that reading. None once the conversation was deleted."""
    run = runs.get(assessment.analysis_id)
    if run is None or assessment.outcome == "not_mentioned":
        return None
    if assessment.outcome == "concern":
        said = [f for f in run.findings if f.get("alert_code") == alert.code]
        same = next((f for f in said if f["priority"] == assessment.priority), None)
        return (same or said[0])["reasoning"] if said else None
    items = run.unclear if assessment.outcome == "unclear" else run.considered
    return next((i["reason"] for i in items or [] if i["lines"] == assessment.lines), None)


def _same_view(last: AlertAssessment, now: dict) -> bool:
    """The model words its explanation anew each time. That alone is not a change."""
    return all(
        (getattr(last, field) or None) == (now.get(field) or None)
        for field in ("outcome", "category", "priority", "lines", "signs")
    )


def _add_first_doubts(
    db: Session, latest: ConversationAnalysis, alert: Alert, lines: list[int]
) -> None:
    """A passage may have been listed as unclear before it became an alert. Keep that visible."""
    wanted, last = set(lines), None
    for run in db.scalars(
        select(ConversationAnalysis).where(
            ConversationAnalysis.recording_id == latest.recording_id,
            ConversationAnalysis.id < latest.id,
        ).order_by(ConversationAnalysis.id)
    ):
        item = next((i for i in run.unclear or [] if wanted & set(i["lines"])), None)
        if item is None:
            continue
        now = {"outcome": "unclear", "category": item["category"], "lines": item["lines"],
               "signs": item.get("signs") or []}
        if last is None or not _same_view(last, now):
            last = AlertAssessment(
                alert_id=alert.id, analysis_id=run.id, engine=run.engine,
                prompt_version=run.prompt_version, heard_seconds=run.heard_seconds, created_at=run.created_at, **now)
            db.add(last)
    db.flush()


def note_unshared(db: Session, known: list[Alert], reported: list[Alert]) -> None:
    """After the AI's last reading, say so on every alert it does not share. None is closed."""
    for alert in known:
        if alert in reported or alert.analysis_engine == analysis.RULES_ENGINE:
            continue
        fixed = alert.analysis_engine == analysis.SAFEGUARD_ENGINE
        db.add(IncidentAction(
            alert_id=alert.id, action=ActionType.UPDATED, note=NOT_SHARED if fixed else WITHDRAWN,
        ))
