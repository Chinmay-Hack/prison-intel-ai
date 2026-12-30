"""The register of prison telephone stations."""

from collections.abc import Sequence

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import utcnow
from app.models import LiveFeedSession, SessionStatus, Telephone, User
from app.services import access_numbers, audit, facilities, live, scope
from app.services.reviews import Refused


def find(db: Session, code: str) -> Telephone | None:
    return db.scalar(select(Telephone).where(Telephone.code == code.strip().upper()))


def reachable(db: Session, request: Request, user: User, code: str) -> Telephone:
    """The station, when it belongs to one of this user's facilities. Otherwise a 404."""
    return scope.find(db, request, user, Telephone, code.strip().upper())


def next_code(db: Session) -> str:
    """The next free PHONE number. Numbers are never used twice, not even after a gap."""
    numbers = [int(code[6:]) for code in db.scalars(
        select(Telephone.code).where(Telephone.code.like("PHONE-%"))) if code[6:].isdigit()]
    return f"PHONE-{max(numbers, default=0) + 1:03d}"


def register(
    db: Session, request: Request | None, user: User | None, entries: Sequence[dict]
) -> list[Telephone]:
    """All of them or none, so a long list never ends up half registered."""
    entries = [dict(entry) for entry in entries]
    first = int(next_code(db)[6:])
    used = {entry.get("code") for entry in entries}
    for entry in entries:
        if not entry.get("code"):  # left empty: the system gives it a number
            while f"PHONE-{first:03d}" in used:
                first += 1
            entry["code"] = f"PHONE-{first:03d}"
            used.add(entry["code"])
    codes = [entry["code"] for entry in entries]
    repeated = sorted({code for code in codes if codes.count(code) > 1})
    if repeated:
        raise Refused(409, f"These station IDs appear twice in the list: {', '.join(repeated)}.")
    taken = db.scalars(
        select(Telephone.code).where(Telephone.code.in_(codes)).order_by(Telephone.code)
    ).all()
    if taken:
        known = "is" if len(taken) == 1 else "are"
        raise Refused(409, f"{', '.join(taken)} {known} already registered. Nothing was added.")
    now = utcnow()
    for entry in entries:
        facility = facilities.named(db, entry["prison"], entry.get("is_demo", False))
        entry |= {"facility_id": facility.id, "prison": facility.name}
    phones = [
        Telephone(
            **entry, created_by_id=user.id if user else None, created_at=now, updated_at=now,
            feed_changed_at=now if entry.get("feed_connected") else None,
        )
        for entry in entries
    ]
    for phone in phones:
        access_numbers.give(db, phone)
        db.add(phone)
        db.flush()
    for phone in phones:
        audit.record(db, request, "telephone.registered", user_id=user.id if user else None,
                     entity_type="telephone", entity_id=phone.code,
                     detail={"prison": phone.prison, "block": phone.block,
                             "authorization": phone.authorization_reference})
    return phones


def _log(db: Session, request: Request, user: User, phone: Telephone, action: str, detail: dict):
    phone.updated_at = utcnow()
    audit.record(db, request, f"telephone.{action}", user_id=user.id, entity_type="telephone",
                 entity_id=phone.code, detail=detail)


def update(db: Session, request: Request, user: User, phone: Telephone, changes: dict) -> None:
    if changes.get("monitoring_authorized") is False and live.call_on(phone.id):
        raise Refused(409, "A call is in progress. Stop it before withdrawing the authorization.")
    if live.call_on(phone.id) and {"audio_source", "channel_layout"} & set(changes):
        raise Refused(409, "A call is in progress. Stop it before changing the audio source.")
    if "prison" in changes:
        facility = facilities.named(db, changes["prison"], phone.is_demo)
        phone.facility_id, changes = facility.id, {**changes, "prison": facility.name}
    changed = {
        key: {"from": getattr(phone, key), "to": value}
        for key, value in changes.items() if getattr(phone, key) != value
    }
    if not changed:
        raise Refused(409, "Nothing was changed.")
    for key, value in changes.items():
        setattr(phone, key, value)
    if phone.monitoring_authorized and not phone.authorization_reference:
        raise Refused(422, "Authorized monitoring needs an authorization reference.")
    _log(db, request, user, phone, "updated", changed)


def renew_number(db: Session, request: Request, user: User, phone: Telephone) -> None:
    """Works during a call too: whoever has joined stays, but the old number lets nobody in."""
    access_numbers.give(db, phone)
    _log(db, request, user, phone, "access_number_renewed", {})


def set_active(db: Session, request: Request, user: User, phone: Telephone, active: bool) -> None:
    if phone.is_active == active:
        raise Refused(409, f"{phone.code} is already {'active' if active else 'inactive'}.")
    if not active and live.call_on(phone.id):
        raise Refused(409, "A call is in progress. Stop it before deactivating this telephone.")
    phone.is_active = active
    _log(db, request, user, phone, "activated" if active else "deactivated", {})


def set_feed(db: Session, request: Request, user: User, phone: Telephone, connected: bool) -> None:
    """Connect or disconnect the simulated feed. A call in progress stands still meanwhile."""
    if phone.feed_connected == connected:
        state = "connected" if connected else "disconnected"
        raise Refused(409, f"The feed of {phone.code} is already {state}.")
    monitor = live.on_telephone(phone.id)
    if live.call_on(phone.id) and not (monitor and monitor.simulated):
        raise Refused(409, "Two phones are using this station. End their call first.")
    phone.feed_connected, phone.feed_changed_at = connected, utcnow()
    if monitor:
        if connected:
            session = db.scalar(
                select(LiveFeedSession).where(LiveFeedSession.code == monitor.code)
            )
            monitor.regain_feed(keep_paused=bool(session and session.paused_at))
        else:
            monitor.lose_feed()
    _log(db, request, user, phone, "feed_connected" if connected else "feed_disconnected",
         {"during_call": monitor.code} if monitor else {})


def counts(db: Session, user: User) -> dict[str, int]:
    """Active stations only, except where the name says otherwise."""
    rows = db.execute(
        select(Telephone.is_active, Telephone.feed_connected, func.count())
        .where(scope.telephones(user))
        .group_by(Telephone.is_active, Telephone.feed_connected)
    ).all()

    def total(matches) -> int:
        return sum(n for active, connected, n in rows if matches(active, connected))

    return {
        "total": total(lambda a, c: True), "active": total(lambda a, c: a),
        "inactive": total(lambda a, c: not a),
        "connected": total(lambda a, c: a and c), "disconnected": total(lambda a, c: a and not c),
        "calls": db.scalar(
            select(func.count()).select_from(LiveFeedSession)
            .where(LiveFeedSession.status == SessionStatus.ACTIVE,
                   LiveFeedSession.telephone_id.is_not(None), scope.sessions(user))
        ) or 0,
    }
