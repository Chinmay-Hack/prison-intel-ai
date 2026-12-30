"""Analysis over past alerts: what keeps coming back, and how incidents compare.

Everything counts telephones and categories. Nothing here is about a person: a telephone is used
by many people, so a pattern says where to look and never who did something.
"""

from collections import Counter, defaultdict
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import joinedload, selectinload

from app.core.config import get_settings
from app.core.permissions import Permission
from app.deps import DbSession, Filters, require
from app.models import Alert, Incident, OfficerFinding, Recording, User, Verdict
from app.schemas import ComparedIncident, IncidentComparison, Patterns, RecurringPattern
from app.services import audit, scope
from app.services.analytics import apply_alert_filters

router = APIRouter(prefix="/api/analysis", tags=["analysis"])

Analyst = Annotated[User, Depends(require(Permission.ANALYSIS_RUN, Permission.TRANSCRIPTS_VIEW))]
WITH_CALL = (joinedload(Alert.recording).joinedload(Recording.telephone),
             selectinload(Alert.findings))


def _verdict(alert: Alert) -> Verdict | None:
    """What an officer concluded last."""
    latest: OfficerFinding | None = max(alert.findings, key=lambda f: f.id, default=None)
    return latest.verdict if latest else None


@router.get("/patterns", response_model=Patterns)
def patterns(db: DbSession, _: Analyst, filters: Filters):
    zone = ZoneInfo(get_settings().timezone)
    alerts = db.scalars(apply_alert_filters(select(Alert), filters).options(*WITH_CALL)).all()
    groups: dict = defaultdict(list)
    hours = [[0] * 24 for _ in range(7)]
    for alert in alerts:
        at = alert.recording.recorded_at.astimezone(zone)
        hours[at.weekday()][at.hour] += 1
        if alert.recording.telephone:
            groups[alert.recording.telephone, alert.category].append(alert)
    recurring = []
    for (phone, category), found in groups.items():
        calls = {alert.recording_id for alert in found}
        if len(calls) < 2:
            continue  # once is not a pattern
        times = [alert.recording.recorded_at for alert in found]
        verdicts = Counter(map(_verdict, found))
        recurring.append(RecurringPattern(
            telephone_code=phone.code, telephone_name=phone.name, prison=phone.prison,
            category=category, conversations=len(calls), first=min(times), last=max(times),
            weeks=len({t.astimezone(zone).isocalendar()[:2] for t in times}),
            confirmed=verdicts[Verdict.CONFIRMED], not_confirmed=verdicts[Verdict.NOT_CONFIRMED],
        ))
    recurring.sort(key=lambda item: (-item.conversations, item.telephone_code, item.category))
    return Patterns(alerts=len(alerts), recurring=recurring[:50], by_hour=hours)


@router.get("/incidents", response_model=IncidentComparison)
def compare(
    request: Request, db: DbSession, user: Analyst,
    code: Annotated[list[str], Query(min_length=2, max_length=4)],
):
    """Two to four incidents side by side, and what they have in common."""
    wanted = set(code)
    incidents = db.scalars(
        select(Incident).where(Incident.code.in_(wanted), scope.incidents(user))
        .options(selectinload(Incident.alerts).options(*WITH_CALL)).order_by(Incident.created_at)
    ).all()
    if missing := wanted - {incident.code for incident in incidents}:
        raise scope.not_found(db, request, user, Incident, missing)
    items = []
    for incident in incidents:
        phones = sorted({a.recording.telephone.code for a in incident.alerts if a.recording.telephone})
        items.append(ComparedIncident(
            code=incident.code, title=incident.title, status=incident.status,
            created_at=incident.created_at, resolved_at=incident.resolved_at,
            alerts=len(incident.alerts), telephone_codes=phones,
            categories=sorted({a.category for a in incident.alerts}),
            languages=sorted({a.recording.language for a in incident.alerts if a.recording.language}),
            confirmed=sum(_verdict(a) == Verdict.CONFIRMED for a in incident.alerts),
        ))
        audit.record(db, request, "incident.compared", user_id=user.id, entity_type="incident",
                     entity_id=incident.code)
    db.commit()

    def shared(field: str) -> list[str]:
        return sorted(set.intersection(*(set(getattr(item, field)) for item in items)))

    return IncidentComparison(items=items, shared_telephones=shared("telephone_codes"),
                              shared_categories=shared("categories"))
