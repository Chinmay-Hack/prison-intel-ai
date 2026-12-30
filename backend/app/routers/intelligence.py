"""How each conversation was interpreted, including the ones that raised no alert."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from app.core.permissions import Permission
from app.deps import CurrentUser, DbSession, can, require
from app.models import ConversationAnalysis, ModelEvaluation, Recording, User
from app.schemas import (
    AnalysisCounts, AnalyzedConsidered, AnalyzedConversation, AnalyzedFinding,
    AnalyzedUnclear, EngineInfo, EvaluationOut, IntelligencePage, QuotedLines,
)
from app.services import analysis, scope
from app.services.analysis import ollama
from app.services.analysis.prompts import PROMPT_VERSION

router = APIRouter(prefix="/api/intelligence", tags=["intelligence"])


Reader = Annotated[User, Depends(require(Permission.INTELLIGENCE_VIEW, Permission.TRANSCRIPTS_VIEW))]


def _engine_user(request: Request, db: DbSession, user: CurrentUser) -> User:
    """Those who work with the results, and the administrator who keeps the engine running."""
    either = Permission.SETTINGS_MANAGE if can(user, Permission.SETTINGS_MANAGE) \
        else Permission.TRANSCRIPTS_VIEW
    return require(either)(request, db, user)


EngineUser = Annotated[User, Depends(_engine_user)]


def _engine(link: analysis.Connection, user: User) -> EngineInfo:
    """Everybody may know whether the AI works. How it runs is for the administrator."""
    if not can(user, Permission.SETTINGS_MANAGE):
        return EngineInfo(provider=analysis.provider(), is_local=analysis.provider() != "claude",
                          state=link.state)
    local = analysis.provider() == "ollama"
    loaded = ollama.memory() if local and link.state == "working" else None
    return EngineInfo(
        provider=analysis.provider(), is_local=analysis.provider() != "claude",
        model=analysis.model_name(), prompt_version=PROMPT_VERSION if local else None,
        memory_gb=loaded["gigabytes"] if loaded else None,
        on_gpu=loaded["on_gpu"] if loaded else None,
        state=link.state, detail=link.detail, checked_at=link.checked_at,
    )


@router.get("/engine", response_model=EngineInfo)
def engine(user: EngineUser):
    """Whether the AI has really answered. Administrators also see the model and its memory."""
    return _engine(analysis.connection(), user)


@router.post("/engine/check", response_model=EngineInfo)
def check_engine(user: Annotated[User, Depends(require(Permission.SETTINGS_MANAGE))]):
    """Load the model and wait for one word from it. No conversation is sent."""
    return _engine(analysis.check_connection(), user)


@router.get("/evaluation", response_model=EvaluationOut | None)
def evaluation(db: DbSession, _: EngineUser):
    """The newest saved measurement on the held-out conversations, if there is one."""
    return db.scalar(
        select(ModelEvaluation).where(ModelEvaluation.dataset.in_(("test", "final-en")))
        .order_by(ModelEvaluation.id.desc()).limit(1)
    )


def _quote(recording: Recording, numbers: list[int]) -> QuotedLines:
    lines = [recording.segments[n] for n in numbers]
    translated = [line.translation for line in lines if line.translation]
    return QuotedLines(
        text=" … ".join(line.text for line in lines),
        translation=" … ".join(translated) or None,
        start_seconds=lines[0].start_seconds,
    )


def _conversation(run: ConversationAnalysis) -> AnalyzedConversation:
    recording = run.recording
    return AnalyzedConversation(
        recording_code=recording.code, title=recording.title, language=recording.language,
        duration_seconds=recording.duration_seconds, is_demo=recording.is_demo,
        engine=run.engine, note=run.note, summary=run.summary, analyzed_at=run.created_at,
        findings=[
            AnalyzedFinding(
                alert_code=item["alert_code"], category=item["category"],
                priority=item["priority"], reasoning=item["reasoning"],
                quote=_quote(recording, item["lines"]),
            )
            for item in run.findings
        ],
        considered=[
            AnalyzedConsidered(quote=_quote(recording, item["lines"]), reason=item["reason"])
            for item in run.considered
        ],
        unclear=[
            AnalyzedUnclear(
                category=item["category"], quote=_quote(recording, item["lines"]),
                reason=item["reason"],
            )
            for item in run.unclear or []
        ],
    )


@router.get("", response_model=IntelligencePage)
def conversations(
    db: DbSession,
    user: Reader,
    outcome: Literal["flagged", "clear"] | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 10,
):
    # Only the newest run of each recording counts, and only runs by a real engine exist here.
    newest = select(func.max(ConversationAnalysis.id)).group_by(ConversationAnalysis.recording_id)
    runs = db.execute(
        select(ConversationAnalysis.id, ConversationAnalysis.findings,
               ConversationAnalysis.considered, ConversationAnalysis.status)
        .where(ConversationAnalysis.id.in_(newest), ConversationAnalysis.engine != "none",
               ConversationAnalysis.recording.has(scope.recordings(user)))
        .order_by(ConversationAnalysis.id.desc())
    ).all()
    everything = runs
    runs = [run for run in runs if run.status != "failed"]
    flagged = [run.id for run in runs if run.findings]
    clear = [run.id for run in runs if not run.findings]
    chosen = {"flagged": flagged, "clear": clear, None: [run.id for run in runs]}[outcome]

    items = db.scalars(
        select(ConversationAnalysis)
        .where(ConversationAnalysis.id.in_(chosen[(page - 1) * page_size:page * page_size]))
        .options(
            joinedload(ConversationAnalysis.recording).selectinload(Recording.segments)
        )
        .order_by(ConversationAnalysis.id.desc())
    )
    return IntelligencePage(
        engine=_engine(analysis.connection(), user),
        counts=AnalysisCounts(
            analyzed=len(runs), failed=len(everything) - len(runs), flagged=len(flagged), clear=len(clear),
            clear_with_strong_wording=sum(
                1 for run in runs if not run.findings and run.considered
            ),
        ),
        items=[_conversation(run) for run in items],
        total=len(chosen), page=page, page_size=page_size,
    )
