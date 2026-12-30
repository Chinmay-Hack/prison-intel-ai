"""Findings from analysts to a superintendent or officer. They never change an alert."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from app.core.permissions import Permission
from app.deps import CurrentUser, DbSession, can, require
from app.models import AnalystFinding, User
from app.routers.alerts import officer_step
from app.schemas import (
    AnalystFindingDetail, AnalystFindingPage, AnalystFindingRequest, AnalystFindingRow, OfficerOut,
    RemarkRequest,
)
from app.services import audit, findings, scope

router = APIRouter(prefix="/api/findings", tags=["findings"])

Author = Annotated[User, Depends(require(Permission.FINDINGS_SUBMIT))]
Receiver = Annotated[User, Depends(require(Permission.FINDINGS_RECEIVE))]


def _reader(request: Request, db: DbSession, user: CurrentUser) -> User:
    either = (Permission.FINDINGS_SUBMIT if can(user, Permission.FINDINGS_SUBMIT)
              else Permission.FINDINGS_RECEIVE)
    return require(either)(request, db, user)


Reader = Annotated[User, Depends(_reader)]
PEOPLE = (joinedload(AnalystFinding.author), joinedload(AnalystFinding.recipient),
          joinedload(AnalystFinding.answered_by), joinedload(AnalystFinding.facility))


def _row(finding: AnalystFinding) -> dict:
    return {
        "code": finding.code, "title": finding.title, "author": finding.author.full_name,
        "recipient": finding.recipient.full_name,
        "facility": finding.facility.name if finding.facility else None,
        "records": len(finding.recording_codes) + len(finding.alert_codes),
        "created_at": finding.created_at, "answered_at": finding.answered_at,
    }


def _detail(db: DbSession, request: Request, user: User, code: str) -> AnalystFindingDetail:
    finding = scope.find(db, request, user, AnalystFinding, code, *PEOPLE)
    return AnalystFindingDetail(
        **_row(finding), body=finding.body, recording_codes=finding.recording_codes,
        alert_codes=finding.alert_codes, answer=finding.answer,
        answered_by=finding.answered_by.full_name if finding.answered_by else None,
        can_answer=findings.can_answer(user, finding),
    )


@router.get("", response_model=AnalystFindingPage)
def list_findings(
    db: DbSession, user: Reader,
    open_only: Annotated[bool, Query(description="Only those without an answer")] = False,
    page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=50)] = 20,
):
    statement = select(AnalystFinding).where(scope.findings(user))
    if open_only:
        statement = statement.where(AnalystFinding.answered_at.is_(None))
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(statement.options(*PEOPLE)
                      .order_by(AnalystFinding.created_at.desc(), AnalystFinding.id.desc())
                      .offset((page - 1) * page_size).limit(page_size))
    return AnalystFindingPage(items=[AnalystFindingRow(**_row(row)) for row in rows], total=total,
                              page=page, page_size=page_size)


@router.get("/recipients", response_model=list[OfficerOut])
def recipients(db: DbSession, user: Author):
    return [OfficerOut(id=p.id, full_name=p.full_name, role_label=p.role.label)
            for p in findings.recipients(db, user)]


@router.post("", response_model=AnalystFindingDetail, status_code=201)
def submit(body: AnalystFindingRequest, request: Request, db: DbSession, user: Author):
    with officer_step(db, request, user, "finding", "new"):
        finding = findings.submit(db, request, user, **body.model_dump())
    return _detail(db, request, user, finding.code)


@router.get("/{code}", response_model=AnalystFindingDetail)
def read(code: str, request: Request, db: DbSession, user: Reader):
    detail = _detail(db, request, user, code)
    audit.record(db, request, "finding.viewed", user_id=user.id, entity_type="finding",
                 entity_id=code)
    db.commit()
    return detail


@router.post("/{code}/answer", response_model=AnalystFindingDetail)
def answer(code: str, body: RemarkRequest, request: Request, db: DbSession, user: Receiver):
    finding = scope.find(db, request, user, AnalystFinding, code)
    with officer_step(db, request, user, "finding", code):
        findings.answer(db, request, finding, user, body.body)
    return _detail(db, request, user, code)
