"""Fill the database with clearly labelled fictional DEMO DATA.

Usage:
    python -m app.seed            add demo data to an empty database
    python -m app.seed --reset    delete everything and seed again
    python -m app.seed --incidents    keep all data and add demo incidents if there are none
    python -m app.seed --telephones   keep all data, add the demo telephones and link demo records
"""

import argparse
import random
import sys
from collections.abc import Iterator, Sequence
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app import demo_content, demo_telephones
from app.core.config import get_settings
from app.core.permissions import ROLE_DEFINITIONS
from app.core.security import hash_password
from app.db import Base, SessionLocal, create_schema, engine, utcnow
from app.demo_content import Conversation
from app.models import (
    ActionType, Alert, AlertAssignment, AlertStatus, Incident, IncidentAction, IncidentEvent,
    IncidentEventType, IncidentStatus, LiveFeedSession, OfficerFinding, OfficerRemark, Priority,
    Recording, RecordingSource, RecordingStatus, Role, SessionStatus, Telephone,
    TranscriptSegment, User, Verdict,
)
from app.services import access_numbers, audit, facilities

DAYS_OF_HISTORY = 90
RECORDINGS_PER_DAY = (4, 10)
CONCERN_SHARE = 0.3

DEMO_USERS = (
    ("admin", "Meera Shenoy", "administrator"),
    ("superintendent", "Arvind Kulkarni", "superintendent"),
    ("officer", "Kavya Hegde", "officer"),
    ("officer2", "Imran Pasha", "officer"),
    ("officer3", "Suresh Gowda", "officer"),
    ("analyst", "Nisha Rao", "analyst"),
)
LOCATIONS = (
    ("Demo Facility North", "Call booth 2"),
    ("Demo Facility North", "Block B common area"),
    ("Demo Facility North", "Infirmary desk"),
    ("Demo Facility South", "Call booth 1"),
    ("Demo Facility South", "Workshop"),
    ("Demo Facility South", "Visitor hall"),
)
CLOSING_REMARKS = (
    "Listened to the full recording and spoke with the block officer. No further action needed.",
    "Reviewed in context. Passed to the welfare officer for follow-up.",
    "Discussed at the shift briefing. Closing after the follow-up check.",
)
VERDICTS = dict(zip(
    CLOSING_REMARKS, (Verdict.NOT_CONFIRMED, Verdict.CONFIRMED, Verdict.UNCLEAR), strict=True
))


def shuffled_forever(
    rng: random.Random, conversations: Sequence[Conversation]
) -> Iterator[Conversation]:
    """Like dealing from a deck, so every category appears in any recent stretch of data."""
    while True:
        yield from rng.sample(conversations, len(conversations))


def seed_roles_and_users(db: Session, password: str) -> dict[str, User]:
    roles = {
        name: Role(name=name, label=d["label"], description=d["description"])
        for name, d in ROLE_DEFINITIONS.items()
    }
    db.add_all(roles.values())
    db.flush()
    users = {
        username: User(
            username=username, full_name=full_name, role_id=roles[role].id,
            all_facilities=True,
            password_hash=hash_password(password), is_demo=True,
        )
        for username, full_name, role in DEMO_USERS
    }
    db.add_all(users.values())
    db.flush()
    return users


def add_recording(
    db: Session, rng: random.Random, number: int, conversation: Conversation, when: datetime
) -> Recording:
    facility, location = rng.choice(LOCATIONS)
    failed = conversation.category is None and rng.random() < 0.04
    duration = round(rng.uniform(70, 420), 1)
    recording = Recording(
        code=f"REC-{when.year}-{number:04d}",
        title=conversation.title,
        source=RecordingSource.UPLOAD,
        status=RecordingStatus.FAILED if failed else RecordingStatus.COMPLETED,
        facility=facility, location=location,
        language=None if failed else conversation.language,
        duration_seconds=duration,
        recorded_at=when,
        created_at=when,
        speech_model=None if failed else "demo-seed",
        processing_seconds=None if failed else round(duration * rng.uniform(0.09, 0.18), 1),
        processed_at=None if failed else when + timedelta(minutes=2),
        error_message="Demo example of a file that could not be decoded." if failed else None,
        summary=None if failed else conversation.summary,
        is_demo=True,
    )
    db.add(recording)
    db.flush()
    if failed:
        return recording

    clock = round(rng.uniform(5, duration - 45), 1)
    for position, line in enumerate(conversation.lines):
        length = round(min(8.0, 1.6 + len(line.text) * 0.07), 1)
        db.add(TranscriptSegment(
            recording_id=recording.id, position=position,
            start_seconds=round(clock, 1), end_seconds=round(clock + length, 1),
            speaker=line.speaker, language=conversation.language,
            text=line.text, translation=line.translation,
        ))
        clock += length + 0.6
    db.flush()
    return recording


def add_alert(
    db: Session, rng: random.Random, number: int, conversation: Conversation,
    recording: Recording, users: dict[str, User], now: datetime,
) -> None:
    segments = recording.segments
    quoted = [segments[i] for i in conversation.evidence]
    created = recording.processed_at + timedelta(seconds=rng.randint(5, 40))
    alert = Alert(
        code=f"ALT-{created.year}-{number:04d}",
        recording_id=recording.id,
        category=conversation.category, priority=conversation.priority,
        status=AlertStatus.PENDING,
        evidence=" … ".join(s.text for s in quoted),
        evidence_translation=(
            " … ".join(s.translation for s in quoted) if quoted[0].translation else None
        ),
        start_seconds=quoted[0].start_seconds, end_seconds=quoted[-1].end_seconds,
        reasoning=conversation.reasoning, uncertainties=list(conversation.uncertainties),
        analysis_engine="demo-seed", created_at=created, updated_at=created, is_demo=True,
    )
    db.add(alert)
    db.flush()

    def log(action, at, actor=None, to_status=None, note=None):
        db.add(IncidentAction(
            alert_id=alert.id, actor_id=actor.id if actor else None, action=action,
            from_status=alert.status.value if to_status else None,
            to_status=to_status.value if to_status else None,
            note=note, created_at=at,
        ))
        if to_status:
            alert.status = to_status
        alert.updated_at = at

    log(ActionType.CREATED, created, note="Raised for human review")

    # Older alerts are mostly closed and recent ones mostly wait, as in a real review queue.
    age_days = (now - created).total_seconds() / 86400
    progress = min(1.0, age_days / 16) * rng.uniform(0.55, 1.35)
    officer = users[rng.choice(("officer", "officer2", "officer3"))]
    superintendent = users["superintendent"]
    clock = created

    def later(low_minutes: float, high_minutes: float) -> datetime | None:
        nonlocal clock
        moment = clock + timedelta(minutes=rng.uniform(low_minutes, high_minutes))
        if moment >= now:
            return None
        clock = moment
        return moment

    if progress < 0.12 or not (at := later(4, 90)):
        return
    alert.assigned_to_id = officer.id
    db.add(AlertAssignment(
        alert_id=alert.id, officer_id=officer.id, assigned_by_id=superintendent.id, created_at=at
    ))
    log(ActionType.ASSIGNED, at, superintendent, note=f"Assigned to {officer.full_name}")

    if progress < 0.25 or not (at := later(5, 120)):
        return
    log(ActionType.ACKNOWLEDGED, at, officer, AlertStatus.ACKNOWLEDGED)

    urgent = conversation.priority in (Priority.HIGH, Priority.CRITICAL)
    if urgent and rng.random() < 0.4 and (at := later(10, 180)):
        log(ActionType.ESCALATED, at, officer, AlertStatus.ESCALATED,
            "Needs a decision from the superintendent")

    if progress < 0.5 or not (at := later(60, 60 * 30)):
        return
    remark = rng.choice(CLOSING_REMARKS)
    closer = superintendent if alert.status == AlertStatus.ESCALATED else officer
    db.add(OfficerRemark(alert_id=alert.id, author_id=closer.id, body=remark, created_at=at))
    alert.verdict = VERDICTS[remark]
    db.add(OfficerFinding(
        alert_id=alert.id, officer_id=closer.id, verdict=alert.verdict, note=remark, created_at=at
    ))
    log(ActionType.REVIEWED, at, closer, note=remark)
    log(ActionType.RESOLVED, at, closer, AlertStatus.RESOLVED, remark)
    alert.resolved_at = at


def seed_telephones(db: Session) -> tuple[int, int]:
    """Register the demo stations that are missing, and link seeded demo recordings to them.

    Only hand-written demo records without audio are linked, by the location they already have.
    """
    present = {phone.code: phone for phone in db.scalars(select(Telephone))}
    missing = [entry for entry in demo_telephones.TELEPHONES if entry["code"] not in present]
    now = utcnow()
    for entry in missing:
        facility = facilities.named(db, entry["prison"], True)
        phone = Telephone(**entry, facility_id=facility.id, feed_changed_at=now)
        access_numbers.give(db, phone)
        db.add(phone)
        audit.record(db, None, "telephone.registered", entity_type="telephone",
                     entity_id=entry["code"], detail={"source": "demo seed"})
    db.flush()
    linked = 0
    for phone in db.scalars(select(Telephone).where(Telephone.is_demo)):
        linked += db.execute(
            update(Recording).where(
                Recording.telephone_id.is_(None), Recording.is_demo, Recording.storage_name.is_(None),
                Recording.source == RecordingSource.UPLOAD,
                Recording.facility == phone.prison, Recording.location == phone.location,
            ).values(telephone_id=phone.id)
        ).rowcount
    facilities.link_records(db)
    db.commit()
    return len(missing), linked


def seed_incidents(db: Session, now: datetime) -> int:
    """Group related demo alerts into one finished, one running and one new demo incident."""
    officers = {user.username: user for user in db.scalars(select(User).where(User.is_demo))}
    creator, senior = officers["officer"], officers["superintendent"]
    related: dict[tuple, list[Alert]] = {}
    for alert in db.scalars(
        select(Alert).join(Alert.recording)
        .where(Alert.is_demo, Alert.incident_id.is_(None), Recording.speech_model == "demo-seed")
        .order_by(Alert.created_at.desc(), Alert.id.desc())
    ):
        related.setdefault((alert.category, alert.recording.facility), []).append(alert)

    made = 0
    for status in (IncidentStatus.RESOLVED, IncidentStatus.IN_PROGRESS, IncidentStatus.OPEN):
        for (category, facility), alerts in related.items():
            closed = [a for a in alerts if a.status == AlertStatus.RESOLVED]
            waiting = [a for a in alerts if a.status != AlertStatus.RESOLVED]
            if status == IncidentStatus.RESOLVED:
                chosen = closed[:2]
            else:
                chosen = waiting[:2] + closed[:1] if waiting else []
            if len(chosen) >= 2:
                break
        else:
            continue
        del related[category, facility]

        latest = max(a.resolved_at or a.created_at for a in chosen)
        steps = iter(latest + (now - latest) * share for share in (0.2, 0.4, 0.6, 0.8))
        opened = next(steps)
        made += 1
        incident = Incident(
            code=f"demo-{made}", status=status, created_by_id=creator.id,
            title=f"Repeated {category.value.replace('_', ' ')} alerts, {facility}",
            description="Similar alerts raised at the same facility, grouped to be reviewed together.",
            created_at=opened, updated_at=opened, is_demo=True, officers=[creator, senior],
        )
        db.add(incident)
        db.flush()
        incident.code = f"INC-{opened.year}-{incident.id:04d}"

        def log(event, at, actor=creator, **fields):
            db.add(IncidentEvent(
                incident_id=incident.id, actor_id=actor.id, event=event, created_at=at, **fields
            ))
            incident.updated_at = at

        log(IncidentEventType.CREATED, opened)
        for alert in chosen:
            alert.incident_id = incident.id
            log(IncidentEventType.ALERT_LINKED, opened, alert_id=alert.id)
            db.add(IncidentAction(
                alert_id=alert.id, actor_id=creator.id, action=ActionType.LINKED,
                note=f"Linked to {incident.code}", created_at=opened,
            ))
        if status != IncidentStatus.OPEN:
            log(IncidentEventType.STARTED, next(steps), senior, from_status="open",
                to_status="in_progress")
            log(IncidentEventType.REMARK_ADDED, next(steps),
                note="Compared the recordings side by side. Asked the block officer for context.")
        if status == IncidentStatus.RESOLVED:
            log(IncidentEventType.RESOLVED, next(steps), senior, from_status="in_progress",
                to_status="resolved", note="All linked alerts reviewed. No open questions remain.")
            incident.resolved_at = incident.updated_at
    db.commit()
    return made


def seed(db: Session, password: str, now: datetime | None = None) -> dict[str, int]:
    now = now or utcnow()
    rng = random.Random(7)
    users = seed_roles_and_users(db, password)

    moments = []
    for days_ago in range(DAYS_OF_HISTORY - 1, -1, -1):
        for _ in range(rng.randint(*RECORDINGS_PER_DAY)):
            moment = now - timedelta(days=days_ago, minutes=rng.randint(20, 1300))
            moments.append(moment)
    moments.sort()

    concerns = shuffled_forever(rng, demo_content.CONCERNS)
    routine = shuffled_forever(rng, demo_content.ROUTINE)
    alerts = 0
    for number, moment in enumerate(moments, start=1):
        conversation = next(concerns if rng.random() < CONCERN_SHARE else routine)
        recording = add_recording(db, rng, number, conversation, moment)
        if conversation.category:
            alerts += 1
            add_alert(db, rng, alerts, conversation, recording, users, now)

    # Finished sessions only: an "active" session with no stream behind it would be false.
    for index, days_ago in enumerate((21, 12, 5, 2), start=1):
        started = now - timedelta(days=days_ago, hours=3)
        db.add(LiveFeedSession(
            code=f"LIVE-{started.year}-{index:04d}", name=f"Simulated monitoring run {index}",
            source=RecordingSource.SIMULATED_LIVE,
            authorization_reference="DEMO-AUTHORIZATION", status=SessionStatus.ENDED,
            chunks_processed=rng.randint(12, 40), started_by_id=users["officer"].id,
            started_at=started, ended_at=started + timedelta(minutes=rng.randint(4, 12)),
            is_demo=True,
        ))
    db.commit()
    seed_telephones(db)
    return {"users": len(users), "recordings": len(moments), "alerts": alerts,
            "incidents": seed_incidents(db, now)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true", help="delete all data first")
    parser.add_argument("--incidents", action="store_true", help="only add demo incidents")
    parser.add_argument("--telephones", action="store_true", help="only add demo telephones")
    options = parser.parse_args()

    password = get_settings().demo_user_password
    if not password:
        sys.exit("DEMO_USER_PASSWORD is empty. Run `python -m app.setup_env` first.")
    if get_settings().is_production:
        sys.exit("Refusing to load demo accounts and demo data in production.")

    create_schema()
    if options.telephones:
        with SessionLocal() as db:
            added, linked = seed_telephones(db)
            print(f"Added DEMO DATA: {added} telephones, {linked} demo recordings linked to them")
        return
    if options.incidents:
        with SessionLocal() as db:
            if db.scalar(select(func.count()).select_from(Incident)):
                sys.exit("There are already incidents. Nothing changed.")
            print(f"Added DEMO DATA: {seed_incidents(db, utcnow())} incidents")
        return
    with SessionLocal() as db:
        if options.reset:
            real = db.scalar(
                select(func.count()).select_from(Recording).where(Recording.is_demo.is_(False))
            )
            if real and input(f"Delete {real} non-demo recordings too? Type yes: ") != "yes":
                sys.exit("Nothing changed.")
        elif db.scalar(select(func.count()).select_from(User)):
            sys.exit("The database already has data. Use --reset to start again.")

    if options.reset:
        Base.metadata.drop_all(engine)
        create_schema()
    with SessionLocal() as db:
        counts = seed(db, password)
    print("Seeded DEMO DATA: " + ", ".join(f"{n} {name}" for name, n in counts.items()))


if __name__ == "__main__":
    main()
