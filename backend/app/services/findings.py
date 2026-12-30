"""What analysts conclude from past conversations, sent to one person who can act on it."""

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import Permission, roles_with
from app.db import utcnow
from app.models import Alert, AnalystFinding, Recording, Role, User
from app.services import audit, scope
from app.services.reviews import Refused


def recipients(db: Session, author: User) -> list[User]:
    """People who may receive findings and share at least one facility with the author."""
    mine = scope.facility_ids(author)
    people = db.scalars(
        select(User).join(User.role)
        .where(User.is_active, Role.name.in_(roles_with(Permission.FINDINGS_RECEIVE)))
        .order_by(Role.id, User.full_name)
    )
    return [person for person in people
            if mine is None or (theirs := scope.facility_ids(person)) is None or mine & theirs]


def submit(db: Session, request: Request, author: User, *, title: str, body: str,
           recipient_id: int, recording_codes: list[str], alert_codes: list[str]) -> AnalystFinding:
    places = set()
    for model, codes in ((Recording, recording_codes), (Alert, alert_codes)):
        wanted = set(codes)
        found = db.scalars(select(model).where(model.code.in_(wanted), scope.of(model, author))).all()
        if missing := wanted - {record.code for record in found}:
            raise Refused(422, f"Not found: {', '.join(sorted(missing))}.")
        places |= {(r if model is Recording else r.recording).facility_id for r in found}
    if not places:
        raise Refused(422, "Name at least one conversation or alert this finding rests on.")
    if len(places) > 1:
        raise Refused(422, "These records come from different facilities. "
                           "Write one finding for each facility.")
    [facility_id] = places
    recipient = next((p for p in recipients(db, author) if p.id == recipient_id), None)
    if recipient is None or not scope.covers(recipient, facility_id):
        raise Refused(422, "Choose a person who works in the facility of these records.")

    now = utcnow()
    finding = AnalystFinding(
        code="", title=title, body=body, recording_codes=sorted(set(recording_codes)),
        alert_codes=sorted(set(alert_codes)), facility_id=facility_id, author_id=author.id,
        recipient_id=recipient.id, created_at=now, updated_at=now,
    )
    db.add(finding)
    db.flush()
    finding.code = f"FND-{now.year}-{finding.id:04d}"
    audit.record(db, request, "finding.submitted", user_id=author.id, entity_type="finding",
                 entity_id=finding.code, detail={"to": recipient.full_name})
    return finding


def can_answer(user: User, finding: AnalystFinding) -> bool:
    from app.deps import can

    return finding.answered_at is None and finding.author_id != user.id and (
        can(user, Permission.FINDINGS_RECEIVE))


def answer(db: Session, request: Request, finding: AnalystFinding, user: User, text: str) -> None:
    if finding.answered_at is not None:
        raise Refused(409, "This finding was already answered.")
    if not can_answer(user, finding):
        raise Refused(403, "Only the person who received the finding can answer it.")
    finding.answer, finding.answered_by_id = text, user.id
    finding.answered_at = finding.updated_at = utcnow()
    audit.record(db, request, "finding.answered", user_id=user.id, entity_type="finding",
                 entity_id=finding.code)
