"""Prison telephone stations: register, change, connect, and see what happened on each."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.permissions import Permission
from app.deps import DbSession, can, require
from app.models import (
    Alert, AlertStatus, AudioSource, LiveFeedSession, Recording, SessionStatus, Telephone, User,
)
from app.routers.alerts import officer_step
from app.routers.live import describe
from app.schemas import (
    BulkRequest, CallRow, FeedRequest, TelephoneCall, TelephoneChange, TelephoneDetail,
    TelephoneList, TelephoneOut, TelephoneRequest,
)
from app.services import live, scope, telephones

router = APIRouter(prefix="/api/telephones", tags=["telephones"])

Viewer = Annotated[User, Depends(require(Permission.DASHBOARD_VIEW))]
Reader = Annotated[User, Depends(require(Permission.TRANSCRIPTS_VIEW))]
Operator = Annotated[User, Depends(require(Permission.MONITORING_MANAGE))]
Manager = Annotated[User, Depends(require(Permission.TELEPHONES_MANAGE))]


def _out(db: Session, phones: list[Telephone], user: User) -> list[TelephoneOut]:
    ids = [phone.id for phone in phones]
    recorded = dict(
        (row[0], row[1:]) for row in db.execute(
            select(Recording.telephone_id, func.count(), func.max(Recording.recorded_at))
            .where(Recording.telephone_id.in_(ids), scope.recordings(user)).group_by(Recording.telephone_id)
        )
    )
    alerts = dict(
        (row[0], row[1:]) for row in db.execute(
            select(Recording.telephone_id, func.count(),
                   func.count().filter(Alert.status == AlertStatus.PENDING))
            .select_from(Alert).join(Alert.recording)
            .where(Recording.telephone_id.in_(ids), scope.recordings(user)).group_by(Recording.telephone_id)
        )
    )
    calls = {
        session.telephone_id: session for session in db.scalars(
            select(LiveFeedSession).where(
                LiveFeedSession.status == SessionStatus.ACTIVE,
                LiveFeedSession.telephone_id.in_(ids),
            ).options(joinedload(LiveFeedSession.recording).selectinload(Recording.alerts),
                      joinedload(LiveFeedSession.telephone))
        )
    }
    show_text = can(user, Permission.TRANSCRIPTS_VIEW)
    show_number = (can(user, Permission.TELEPHONES_MANAGE)
                   or can(user, Permission.MONITORING_MANAGE))

    def call(phone: Telephone) -> TelephoneCall | None:
        session = calls.get(phone.id)
        # Others only see that the station is in a call.
        if session is None or not can(user, Permission.LIVE_VIEW):
            return None
        fields = describe(session, user, len(session.recording.alerts) if session.recording else 0)
        return TelephoneCall(
            **{key: fields[key] for key in (
                "code", "state", "started_at", "heard_seconds", "duration_seconds", "alert_count",
                "language", "work", "can_control", "kind", "phones",
            )},
            name=session.name if show_text else None,
        )

    def status(phone: Telephone) -> str:
        if not phone.is_active:
            return "inactive"
        if phone.id in calls:
            return "in_call"
        return "idle" if phone.feed_connected else "disconnected"

    return [
        TelephoneOut(
            code=p.code, name=p.name, prison=p.prison, block=p.block,
            station_number=p.station_number, access_number=p.access_number if show_number else None,
            location=p.location, description=p.description,
            is_active=p.is_active, feed_connected=p.feed_connected,
            feed_changed_at=p.feed_changed_at,
            audio_source=p.audio_source or AudioSource.SIMULATED, channel_layout=p.channel_layout,
            monitoring_authorized=p.monitoring_authorized,
            authorization_reference=p.authorization_reference, is_demo=p.is_demo,
            created_at=p.created_at, updated_at=p.updated_at, status=status(p),
            call_count=recorded.get(p.id, (0, None))[0],
            alert_count=alerts.get(p.id, (0, 0))[0], pending_alerts=alerts.get(p.id, (0, 0))[1],
            last_activity_at=max(
                (at for at in (recorded.get(p.id, (0, None))[1],) if at), default=None),
            call=call(p),
        )
        for p in phones
    ]


@router.get("", response_model=TelephoneList)
def list_telephones(
    db: DbSession,
    user: Viewer,
    q: Annotated[str, Query(max_length=120)] = "",
    prison: Annotated[str | None, Query(max_length=120)] = None,
    block: Annotated[str | None, Query(max_length=80)] = None,
    status: Literal["active", "inactive", "in_call", "idle", "disconnected"] | None = None,
):
    statement = select(Telephone).where(scope.telephones(user))
    if term := q.strip():
        statement = statement.where(or_(*(
            column.icontains(term, autoescape=True) for column in (
                Telephone.code, Telephone.name, Telephone.prison, Telephone.block,
                Telephone.station_number, Telephone.location,
            )
        )))
    if prison:
        statement = statement.where(Telephone.prison == prison)
    if block:
        statement = statement.where(Telephone.block == block)
    items = _out(db, list(db.scalars(statement.order_by(Telephone.code))), user)
    if status == "active":
        items = [item for item in items if item.is_active]
    elif status:
        items = [item for item in items if item.status == status]
    areas = db.execute(
        select(Telephone.prison, Telephone.block).where(scope.telephones(user)).distinct()
        .order_by(Telephone.prison, Telephone.block)
    ).all()
    return TelephoneList(
        items=items, counts=telephones.counts(db, user),
        areas=[{"prison": prison, "block": block} for prison, block in areas],
    )


def _detail(db: Session, request: Request, code: str, user: User) -> TelephoneDetail:
    db.expire_all()
    phone = telephones.reachable(db, request, user, code)
    calls = db.scalars(
        select(Recording).where(Recording.telephone_id == phone.id, scope.recordings(user))
        .options(selectinload(Recording.alerts), joinedload(Recording.live_session))
        .order_by(Recording.recorded_at.desc(), Recording.id.desc()).limit(50)
    )
    return TelephoneDetail(
        **_out(db, [phone], user)[0].model_dump(),
        calls=[
            CallRow(
                recording_code=r.code, session_code=r.live_session.code if r.live_session else None,
                title=r.title, source=r.source, status=r.status, language=r.language,
                duration_seconds=r.duration_seconds, recorded_at=r.recorded_at,
                alert_count=len(r.alerts), is_demo=r.is_demo,
            )
            for r in calls
        ],
    )


@router.get("/next-code", response_model=dict[str, str])
def next_code(db: DbSession, _: Manager):
    """The number the next telephone gets when none is typed in."""
    return {"code": telephones.next_code(db)}


@router.get("/{code}", response_model=TelephoneDetail)
def get_telephone(code: str, request: Request, db: DbSession, user: Reader):
    """The station with its latest 50 calls."""
    return _detail(db, request, code, user)


def _register(db: Session, request: Request, user: User, entries: list[TelephoneRequest]):
    label = entries[0].code or "new" if len(entries) == 1 else f"{len(entries)} telephones"
    try:
        with officer_step(db, request, user, "telephone", label):
            return telephones.register(db, request, user, [e.model_dump() for e in entries])
    except IntegrityError:  # somebody else registered the same ID at this very moment
        db.rollback()
        raise HTTPException(409, "One of these station IDs was just registered.") from None


@router.post("", response_model=TelephoneOut, status_code=201)
def register(body: TelephoneRequest, request: Request, db: DbSession, user: Manager):
    return _out(db, _register(db, request, user, [body]), user)[0]


@router.post("/bulk", response_model=list[TelephoneOut], status_code=201)
def register_many(body: BulkRequest, request: Request, db: DbSession, user: Manager):
    """Registers every telephone in the list, or none when one of them is refused."""
    return _out(db, _register(db, request, user, body.telephones), user)


@router.patch("/{code}", response_model=TelephoneOut)
def change(code: str, body: TelephoneChange, request: Request, db: DbSession, user: Manager):
    phone = telephones.reachable(db, request, user, code)
    with officer_step(db, request, user, "telephone", phone.code):
        telephones.update(db, request, user, phone, body.model_dump(exclude_unset=True))
    return _out(db, [phone], user)[0]


@router.post("/{code}/access-number", response_model=TelephoneOut)
def renew_number(code: str, request: Request, db: DbSession, user: Manager):
    """Give the telephone a new access number. Calls are joined with QR codes, not with it."""
    phone = telephones.reachable(db, request, user, code)
    with officer_step(db, request, user, "telephone", phone.code):
        telephones.renew_number(db, request, user, phone)
    return _out(db, [phone], user)[0]


@router.post("/{code}/activate", response_model=TelephoneOut)
def activate(code: str, request: Request, db: DbSession, user: Manager):
    return _switch(db, request, user, code, True)


@router.post("/{code}/deactivate", response_model=TelephoneOut)
def deactivate(code: str, request: Request, db: DbSession, user: Manager):
    return _switch(db, request, user, code, False)


def _switch(db: Session, request: Request, user: User, code: str, active: bool) -> TelephoneOut:
    phone = telephones.reachable(db, request, user, code)
    with officer_step(db, request, user, "telephone", phone.code):
        telephones.set_active(db, request, user, phone, active)
    return _out(db, [phone], user)[0]


@router.post("/{code}/feed", response_model=TelephoneOut)
def switch_feed(code: str, body: FeedRequest, request: Request, db: DbSession, user: Operator):
    """Connect or disconnect the simulated audio feed. No real line is involved."""
    phone = telephones.reachable(db, request, user, code)
    with officer_step(db, request, user, "telephone", phone.code):
        telephones.set_feed(db, request, user, phone, body.connected)
    if monitor := live.on_telephone(phone.id):
        monitor.touch()
    return _out(db, [phone], user)[0]
