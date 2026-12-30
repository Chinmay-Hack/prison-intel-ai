"""Officer steps on alerts and incidents: who may do what, in which order, and what is recorded."""

from concurrent.futures import ThreadPoolExecutor
from itertools import count

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DatabaseError

from app.db import SessionLocal, create_schema, engine, utcnow
from app.models import (
    APPEND_ONLY_TABLES, ActionType, Alert, AlertAssessment, AlertStatus, AuditLog, Category, Incident,
    IncidentAction, IncidentEvent, Priority, Recording, RecordingSource, RecordingStatus, User,
)

NOTE = "Listened to the passage twice."
numbers = count(1)


def new_alert(priority: Priority = Priority.HIGH, is_demo: bool = False) -> str:
    code, now = f"ALT-TEST-{next(numbers):04d}", utcnow()
    with SessionLocal() as db:
        recording = Recording(
            code=code.replace("ALT", "REC"), title="Test call", source=RecordingSource.UPLOAD,
            status=RecordingStatus.COMPLETED, recorded_at=now, created_at=now, is_demo=is_demo,
        )
        db.add(recording)
        db.flush()
        alert = Alert(
            code=code, recording_id=recording.id, category=Category.THREATENING_STATEMENT,
            priority=priority, status=AlertStatus.PENDING, evidence="Watch your back.",
            start_seconds=4, end_seconds=7, reasoning="AI reasoning", uncertainties=["Tone"],
            analysis_engine="test", created_at=now, updated_at=now, is_demo=is_demo,
        )
        db.add(alert)
        db.flush()
        db.add(IncidentAction(alert_id=alert.id, action=ActionType.CREATED, created_at=now))
        db.add(AlertAssessment(alert_id=alert.id, outcome="concern", analysis_id=0, engine="test"))
        db.commit()
    return code


def user_id(username: str) -> int:
    with SessionLocal() as db:
        return db.scalar(select(User.id).where(User.username == username))


def step(client, code: str, name: str, expect: int = 200, **body) -> dict:
    area = "incidents" if code.startswith("INC") else "alerts"
    reply = client.post(f"/api/{area}/{code}/{name}", json=body or None)
    assert reply.status_code == expect, f"{name}: {reply.status_code} {reply.text}"
    return reply.json()


def settle(client, code: str, *, escalate: bool = False) -> dict:
    """Take an alert from pending to resolved."""
    step(client, code, "acknowledge")
    if escalate:
        step(client, code, "escalate", reason="Needs a senior decision")
    step(client, code, "finding", verdict="not_confirmed", note=NOTE)
    return step(client, code, "resolve", note="Nothing further to do")


def open_incident(client, *codes: str, title: str = "Test incident") -> dict:
    reply = client.post("/api/incidents", json={"title": title, "alert_codes": list(codes)})
    assert reply.status_code == 201, reply.text
    return reply.json()


def audit_trail(code: str) -> list[tuple[str, str, bool]]:
    with SessionLocal() as db:
        return [tuple(row) for row in db.execute(
            select(User.username, AuditLog.action, AuditLog.success)
            .join(User, User.id == AuditLog.user_id)
            .where(AuditLog.entity_id == code, AuditLog.action.not_like("%.viewed"))
            .order_by(AuditLog.id)
        )]


@pytest.fixture
def officer(sign_in):
    return sign_in("officer")


@pytest.fixture
def other(sign_in):
    return sign_in("officer2")


@pytest.fixture
def senior(sign_in):
    return sign_in("superintendent")


# --- Alerts: the full path ----------------------------------------------------------

def test_an_alert_goes_from_pending_to_resolved_and_back(officer, senior):
    code = new_alert()
    seen = step(officer, code, "acknowledge")
    assert seen["status"] == "acknowledged"
    assert seen["acknowledged"]["by"] == "Kavya Hegde" and seen["acknowledged"]["at"]

    step(officer, code, "assign", officer_id=user_id("officer"))
    step(officer, code, "remarks", body="Asked the block officer for context.")
    raised = step(officer, code, "escalate", reason="Possible threat to a named person")
    last = raised["actions"][-1]
    assert (last["action"], last["actor"], last["note"], last["from_status"], last["to_status"]) == (
        "escalated", "Kavya Hegde", "Possible threat to a named person", "acknowledged", "escalated"
    )

    step(senior, code, "finding", verdict="confirmed", note=NOTE)
    done = step(senior, code, "resolve", note="Welfare officer informed")
    assert done["status"] == "resolved" and done["verdict"] == "confirmed"

    again = step(officer, code, "reopen", reason="New information arrived")
    assert again["status"] == "pending" and again["acknowledged"] is None
    # The earlier conclusion is kept, but it no longer counts as the current one.
    assert again["verdict"] is None
    assert [f["is_current"] for f in again["officer_findings"]] == [False]
    assert [a["action"] for a in again["actions"]] == [
        "created", "acknowledged", "assigned", "remark_added", "escalated", "reviewed", "resolved",
        "reopened",
    ]
    assert audit_trail(code) == [
        ("officer", "alert.acknowledged", True), ("officer", "alert.assigned", True),
        ("officer", "alert.remark_added", True), ("officer", "alert.escalated", True),
        ("superintendent", "alert.reviewed", True), ("superintendent", "alert.resolved", True),
        ("officer", "alert.reopened", True),
    ]


def test_officer_findings_never_overwrite_the_ai_observation(officer):
    code = new_alert()
    before = officer.get(f"/api/alerts/{code}").json()
    after = settle(officer, code)
    for field in ("evidence", "reasoning", "uncertainties", "category", "priority",
                  "requires_human_review"):
        assert after[field] == before[field]
    [finding] = after["officer_findings"]
    assert finding["officer"] == "Kavya Hegde" and finding["note"] == NOTE and finding["is_current"]


# --- Alerts: what is refused --------------------------------------------------------

BODIES = {
    "acknowledge": {}, "finding": {"verdict": "unclear", "note": NOTE},
    "resolve": {"note": NOTE}, "reopen": {"reason": NOTE}, "escalate": {"reason": NOTE},
}


@pytest.mark.parametrize("state, refused", [
    ("pending", {"finding", "resolve", "reopen"}),
    ("acknowledged", {"acknowledge", "reopen", "resolve"}),  # resolve still needs a finding
    ("escalated", {"acknowledge", "reopen", "escalate"}),
    ("resolved", {"acknowledge", "finding", "resolve", "escalate"}),
])
def test_steps_out_of_order_are_refused_and_change_nothing(officer, senior, state, refused):
    code = new_alert()
    if state == "resolved":
        settle(officer, code)
    elif state != "pending":
        step(officer, code, "acknowledge")
        if state == "escalated":
            step(officer, code, "escalate", reason=NOTE)
            # The superintendent needs a finding too.
            step(senior, code, "resolve", expect=409, note=NOTE)
    before, trail = officer.get(f"/api/alerts/{code}").json(), audit_trail(code)
    assert before["status"] == state
    for name in refused:
        step(officer, code, name, expect=409, **BODIES[name])
    assert officer.get(f"/api/alerts/{code}").json() == before and audit_trail(code) == trail


def test_the_offered_steps_match_what_the_api_accepts(officer, senior):
    fresh = officer.get(f"/api/alerts/{new_alert()}").json()
    assert set(fresh["allowed_steps"]) == {"acknowledge", "assign", "remark", "escalate"}
    code = new_alert()
    assert set(senior.get(f"/api/alerts/{code}").json()["allowed_steps"]) == {"assign", "remark"}
    settle(officer, code)
    closed = officer.get(f"/api/alerts/{code}").json()
    assert set(closed["allowed_steps"]) == {"remark", "reopen"}


@pytest.mark.parametrize("name, body", [
    ("escalate", {"reason": "   "}), ("escalate", {}), ("resolve", {"note": ""}),
    ("reopen", {"reason": "no"}), ("remarks", {"body": "  "}),
    ("finding", {"verdict": "guilty", "note": NOTE}), ("finding", {"verdict": "confirmed"}),
])
def test_reasons_and_notes_are_required(officer, name, body):
    code = new_alert()
    assert officer.post(f"/api/alerts/{code}/{name}", json=body).status_code == 422
    assert officer.get(f"/api/alerts/{code}").json()["status"] == "pending"


def test_unknown_alert(officer):
    step(officer, "ALT-NONE", "acknowledge", expect=404)


# --- Alerts: roles ------------------------------------------------------------------

def test_analysts_and_visitors_cannot_act(sign_in, anonymous):
    code, analyst = new_alert(), sign_in("analyst")
    paths = [f"alerts/{code}/{name}" for name in (*BODIES, "assign", "remarks")] + ["incidents"]
    for path in paths:
        assert analyst.post(f"/api/{path}", json={}).status_code == 403, path
        assert anonymous.post(f"/api/{path}", json={}).status_code == 401, path
    for path in ("officers", "audit", "dashboard/activity"):
        assert analyst.get(f"/api/{path}").status_code == 403, path
    made = open_incident(sign_in("officer"), code)
    seen = analyst.get(f"/api/incidents/{made['code']}").json()
    assert seen["allowed_steps"] == [] and seen["title"] == "Test incident"  # reading only
    for name in ("start", "closure", "resolve", "return", "reopen", "remarks", "officers", "alerts"):
        assert analyst.post(f"/api/incidents/{made['code']}/{name}", json={}).status_code == 403
    assert analyst.get(f"/api/alerts/{code}").json()["allowed_steps"] == []


def test_administrators_see_no_remarks_or_findings(officer, sign_in):
    code = new_alert()
    step(officer, code, "remarks", body="secret-remark")
    step(officer, code, "acknowledge")
    step(officer, code, "finding", verdict="confirmed", note="secret-finding")
    incident = open_incident(officer, code, title="secret-title")["code"]
    admin = sign_in("admin")
    for path in (f"alerts/{code}", "dashboard/activity?limit=50", f"alerts?q={code}", "incidents",
                 f"incidents/{incident}", f"recordings/{code.replace('ALT', 'REC')}"):
        assert admin.get(f"/api/{path}").status_code == 403, path
    for path in ("reports", "audit", "dashboard/admin"):
        assert "secret" not in admin.get(f"/api/{path}").text, path


def test_only_senior_officers_assign_other_people(officer, other, senior):
    code = new_alert()
    step(officer, code, "assign", expect=403, officer_id=user_id("officer2"))
    assert audit_trail(code) == [("officer", "alert.refused", False)]

    given = step(senior, code, "assign", officer_id=user_id("officer2"))
    assert given["assigned_officer"]["full_name"] == "Imran Pasha"
    assert given["assigned_officer"]["role_label"]
    step(officer, code, "assign", expect=403, officer_id=user_id("officer"))
    step(senior, code, "assign", expect=409, officer_id=user_id("officer2"))
    moved = step(senior, code, "assign", officer_id=user_id("officer"))
    assert moved["actions"][-1]["note"] == "Assigned to Kavya Hegde, was Imran Pasha"


def test_alerts_can_only_be_assigned_to_people_who_review_alerts(senior):
    code = new_alert()
    for wrong in (user_id("analyst"), 999_999):
        step(senior, code, "assign", expect=422, officer_id=wrong)
    names = {person["full_name"] for person in senior.get("/api/officers").json()}
    assert "Kavya Hegde" in names and "Nisha Rao" not in names


def test_an_assigned_alert_belongs_to_its_officer(officer, other, senior):
    code = new_alert()
    step(senior, code, "assign", officer_id=user_id("officer2"))
    step(officer, code, "acknowledge", expect=403)
    step(other, code, "acknowledge")
    step(officer, code, "finding", expect=403, verdict="confirmed", note=NOTE)
    # Anyone who reviews alerts may still comment or raise the alarm.
    step(officer, code, "remarks", body="I heard something similar yesterday.")
    step(officer, code, "escalate", reason="Similar to an earlier call")


def test_an_escalated_alert_is_closed_by_a_senior_officer(officer, senior):
    code = new_alert()
    step(officer, code, "acknowledge")
    step(officer, code, "escalate", reason=NOTE)
    step(officer, code, "finding", verdict="confirmed", note=NOTE)
    step(officer, code, "resolve", expect=403, note=NOTE)
    assert step(senior, code, "resolve", note=NOTE)["status"] == "resolved"


def test_two_officers_cannot_acknowledge_the_same_alert(sign_in):
    clients = [sign_in("officer"), sign_in("officer2"), sign_in("officer3")] * 2
    code = new_alert()
    with ThreadPoolExecutor(len(clients)) as pool:
        replies = list(pool.map(lambda c: c.post(f"/api/alerts/{code}/acknowledge"), clients))
    assert sorted(r.status_code for r in replies) == [200] + [409] * 5
    assert len([row for row in audit_trail(code) if row[1] == "alert.acknowledged"]) == 1


# --- Incidents ----------------------------------------------------------------------

def test_an_incident_runs_from_alerts_to_resolution_and_back(officer, other, senior):
    first, second, third = new_alert(Priority.LOW), new_alert(Priority.CRITICAL), new_alert()
    step(senior, second, "assign", officer_id=user_id("officer2"))
    made = open_incident(officer, first, second)
    code = made["code"]
    assert code.startswith("INC-") and made["status"] == "open" and made["priority"] == "critical"
    assert {a["code"] for a in made["alerts"]} == {first, second}
    # The creator and whoever already held an alert are responsible from the start.
    assert {o["full_name"] for o in made["officers"]} == {"Kavya Hegde", "Imran Pasha"}
    assert officer.get(f"/api/alerts/{first}").json()["incident"]["code"] == code

    linked = officer.post(f"/api/incidents/{code}/alerts", json={"alert_codes": [third]}).json()
    assert linked["alert_count"] == 3
    step(officer, code, "remarks", body="Same call booth each time.")
    step(officer, code, "closure", expect=409, note=NOTE)
    step(officer, code, "resolve", expect=403, note=NOTE)  # officers never close it themselves
    assert step(officer, code, "start")["status"] == "in_progress"

    blocked = step(officer, code, "closure", expect=409, note=NOTE)
    assert first in blocked["detail"] and "Resolve every linked alert first" in blocked["detail"]
    settle(other, second)
    for alert in (first, third):
        settle(officer, alert)
    step(senior, code, "resolve", expect=409, note=NOTE)  # nobody has asked for it yet
    asked = step(officer, code, "closure", note="All three alerts reviewed")
    assert asked["status"] == "in_progress" and asked["closure_requested_at"]
    assert set(asked["allowed_steps"]) == {"remark"}
    listed = senior.get("/api/incidents", params={"awaiting": True, "page_size": 50}).json()
    assert code in [row["code"] for row in listed["items"]]
    sent_back = step(senior, code, "return", reason="Check the visitor log as well")
    assert sent_back["closure_requested_at"] is None and "request_closure" not in sent_back["allowed_steps"]
    step(officer, code, "closure", note="Visitor log checked")
    done = step(senior, code, "resolve", note="Agreed")
    assert done["status"] == "resolved" and done["resolved_at"] and done["open_alerts"] == 0
    assert set(done["allowed_steps"]) == {"remark", "reopen"}

    # Reopening an alert reopens the incident that depends on it, so only the superintendent may.
    step(officer, first, "reopen", expect=403, reason=NOTE)
    step(officer, code, "reopen", expect=403, reason=NOTE)
    step(senior, first, "reopen", reason="Second witness came forward")
    again = officer.get(f"/api/incidents/{code}").json()
    assert again["status"] == "in_progress" and again["resolved_at"] is None
    assert [e["event"] for e in again["events"]] == [
        "created", "alert_linked", "alert_linked", "alert_linked", "remark_added", "started",
        "closure_requested", "returned", "closure_requested", "resolved", "reopened",
    ]
    assert first in again["events"][-1]["note"]
    assert [row[1] for row in audit_trail(code) if row[2]] == [
        "incident.created", "incident.alert_linked", "incident.alert_linked",
        "incident.alert_linked", "incident.remark_added", "incident.started",
        "incident.closure_requested", "incident.returned", "incident.closure_requested",
        "incident.resolved", "incident.reopened",
    ]


def test_linking_rules(officer):
    first, second = new_alert(), new_alert()
    code = open_incident(officer, first)["code"]
    rival = open_incident(officer, second)["code"]

    def link(incident, *alerts):
        return officer.post(f"/api/incidents/{incident}/alerts", json={"alert_codes": alerts})

    assert "already belongs to this incident" in link(code, first).json()["detail"]
    free = new_alert()
    taken = link(code, free, second)
    assert taken.status_code == 409 and rival in taken.json()["detail"]
    # Nothing is linked when one of the alerts cannot be.
    assert officer.get(f"/api/alerts/{free}").json()["incident"] is None
    assert link(code, new_alert(is_demo=True)).status_code == 409
    assert link(code, "ALT-NONE").status_code == 404
    assert link(code).status_code == 422
    unlinked = officer.post("/api/incidents", json={"title": "No alerts", "alert_codes": []})
    assert unlinked.status_code == 422


def test_unlinking_needs_a_reason_and_keeps_one_alert(officer):
    first, second = new_alert(), new_alert()
    code = open_incident(officer, first, second)["code"]
    step(officer, code, f"alerts/{first}/unlink", expect=422, reason="")
    left = step(officer, code, f"alerts/{first}/unlink", reason="Different people")
    assert [a["code"] for a in left["alerts"]] == [second]
    assert left["events"][-1]["alert_code"] == first
    step(officer, code, f"alerts/{second}/unlink", expect=409, reason="Not related")
    step(officer, code, f"alerts/{first}/unlink", expect=409, reason="Already gone")


def test_incident_roles(officer, other, senior):
    code = open_incident(officer, new_alert())["code"]
    step(other, code, "start", expect=404)  # not one of this officer's incidents
    assert audit_trail(code)[-1] == ("officer2", "access.refused", False)
    step(senior, code, "start", expect=403)
    assert audit_trail(code)[-1] == ("superintendent", "incident.refused", False)
    both = [user_id("officer"), user_id("officer2")]
    step(officer, code, "officers", expect=403, officer_ids=both)
    step(senior, code, "officers", expect=422, officer_ids=[user_id("analyst")])
    step(senior, code, "officers", expect=422, officer_ids=[])
    changed = step(senior, code, "officers", officer_ids=both)
    assert changed["events"][-1]["note"] == "Added Imran Pasha"
    step(other, code, "start")


def test_incident_list_filters_agree_with_its_counts(officer):
    word = f"zebra{next(numbers)}"
    codes = [open_incident(officer, new_alert(), title=f"{word} {i}")["code"] for i in range(3)]
    step(officer, codes[0], "start")
    found = officer.get("/api/incidents", params={"q": word}).json()
    assert found["total"] == 3
    assert found["status_counts"] == {"open": 2, "in_progress": 1, "resolved": 0}
    for status, total in found["status_counts"].items():
        page = officer.get("/api/incidents", params={"q": word, "status": status}).json()
        assert page["total"] == len(page["items"]) == total
    mine = officer.get("/api/incidents", params={"q": word, "mine": True}).json()
    assert mine["total"] == 3
    for sort in ("updated", "newest", "priority"):
        assert officer.get("/api/incidents", params={"sort": sort}).status_code == 200


# --- Lists and dashboard ------------------------------------------------------------

def test_dashboard_counts_follow_the_alerts(officer):
    def figures():
        return officer.get("/api/dashboard/overview").json()["kpis"]

    before, code = figures(), new_alert()
    assert figures()["pending_reviews"]["value"] == before["pending_reviews"]["value"] + 1
    step(officer, code, "acknowledge")
    assert figures()["acknowledged"] == before["acknowledged"] + 1
    step(officer, code, "escalate", reason=NOTE)
    now = figures()
    assert now["escalated"] == before["escalated"] + 1
    assert now["acknowledged"] == before["acknowledged"]
    statuses = officer.get("/api/alerts").json()["status_counts"]
    assert sum(statuses.values()) == officer.get("/api/alerts").json()["total"]


def test_activity_shows_alert_and_incident_work(officer):
    alert = new_alert()
    incident = open_incident(officer, alert)["code"]
    step(officer, incident, "remarks", body="Checking the visitor log.")
    latest = officer.get("/api/dashboard/activity").json()
    assert (latest[0]["code"], latest[0]["action"]) == (incident, "remark_added")
    assert latest[0]["actor"] == "Kavya Hegde"


def test_alerts_can_be_narrowed_to_mine_or_unassigned(officer):
    code = new_alert()
    found = lambda who: {  # noqa: E731
        a["code"] for a in
        officer.get("/api/alerts", params={"assigned": who, "page_size": 100}).json()["items"]
    }
    assert code in found("nobody") and code not in found("me")
    step(officer, code, "assign", officer_id=user_id("officer"))
    assert code in found("me") and code not in found("nobody")


def test_alerts_already_in_an_incident_can_be_left_out(officer):
    free, taken = new_alert(), new_alert()
    open_incident(officer, taken)
    for wanted, expected in ((False, {free}), (True, {taken}), (None, {free, taken})):
        params = {"page_size": 100} | ({} if wanted is None else {"in_incident": wanted})
        reply = officer.get("/api/alerts", params=params).json()
        assert {a["code"] for a in reply["items"]} & {free, taken} == expected
        assert reply["total"] == sum(reply["status_counts"].values())


def test_demo_incidents_are_labelled_and_consistent(officer):
    with SessionLocal() as db:
        demo = db.scalars(select(Incident).where(Incident.is_demo)).all()
        assert {i.status.value for i in demo} == {"open", "in_progress", "resolved"}
        for incident in demo:
            assert len(incident.alerts) >= 2 and all(a.is_demo for a in incident.alerts)
            if incident.status == "resolved":
                assert all(a.status == "resolved" for a in incident.alerts)
            times = [event.created_at for event in incident.events]
            assert times == sorted(times) and times[-1] <= utcnow()


# --- The audit trail cannot be rewritten ---------------------------------------------

@pytest.mark.parametrize("table", APPEND_ONLY_TABLES)
@pytest.mark.parametrize("change", ["UPDATE {} SET id = id", "DELETE FROM {}"])
def test_the_database_refuses_to_change_history(officer, table, change):
    code = new_alert()
    step(officer, code, "acknowledge")
    with engine.connect() as connection:
        before = connection.scalar(text(f"SELECT count(*) FROM {table}"))
        assert before, f"{table} is empty, so this would prove nothing"
        with pytest.raises(DatabaseError, match="append-only"):
            connection.execute(text(change.format(table)))
        connection.rollback()
        assert connection.scalar(text(f"SELECT count(*) FROM {table}")) == before


def test_the_api_offers_no_way_to_change_history(senior, sign_in):
    schema = senior.get("/api/openapi.json")
    paths = schema.json()["paths"] if schema.status_code == 200 else {}
    from app.main import app
    paths = paths or app.openapi()["paths"]
    assert "/api/audit" in paths and set(paths["/api/audit"]) == {"get"}
    changing = {m for path, item in paths.items() if "alert" in path or "incident" in path
                for m in item} & {"put", "patch", "delete"}
    assert not changing


def test_audit_trail_is_readable_only_by_administrators(officer, senior, sign_in):
    code = new_alert()
    step(officer, code, "acknowledge")
    for client in (officer, senior, sign_in("analyst")):
        assert client.get("/api/audit").status_code == 403
    admin = sign_in("admin")
    for reader in (admin,):
        [entry] = reader.get("/api/audit", params={"q": code}).json()["items"]
        assert (entry["username"], entry["action"], entry["entity_id"]) == (
            "officer", "alert.acknowledged", code
        )
        assert entry["detail"] == {"from": "pending", "to": "acknowledged"} and entry["created_at"]
    only = admin.get("/api/audit", params={"area": "incident", "page_size": 100}).json()["items"]
    assert only and all(e["action"].startswith("incident") for e in only)


# --- Upgrading a phase 2 database ------------------------------------------------------

def test_an_older_database_accepts_the_new_steps(officer):
    """Put the old CHECK rule back, as databases made before this phase have it."""
    old = "'created','acknowledged','assigned','remark_added','escalated','resolved','reopened'"
    with SessionLocal() as db:
        kept = db.scalar(select(func.count()).select_from(IncidentAction))
    with engine.begin() as connection:
        if engine.dialect.name == "postgresql":
            connection.execute(text("ALTER TABLE incident_actions DROP CONSTRAINT ck_actiontype"))
            connection.execute(text(
                "ALTER TABLE incident_actions ADD CONSTRAINT ck_actiontype "
                f"CHECK (action IN ({old})) NOT VALID"
            ))
        else:
            made = connection.scalar(text(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='incident_actions'"
            ))
            start = made.index("CHECK (action IN (")
            narrowed = made[:start] + f"CHECK (action IN ({old}))" + made[made.index("))", start) + 2:]
            assert "reviewed" not in narrowed
            connection.execute(text("PRAGMA writable_schema=ON"))
            connection.execute(
                text("UPDATE sqlite_master SET sql=:sql WHERE type='table' AND name='incident_actions'"),
                {"sql": narrowed},
            )
            connection.execute(text("PRAGMA writable_schema=RESET"))
    engine.dispose()

    create_schema()
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(IncidentAction)) == kept
    settle(officer, new_alert())
    with engine.connect() as connection, pytest.raises(DatabaseError, match="append-only"):
        connection.execute(text("DELETE FROM incident_actions"))


def test_history_survives_in_both_places(officer):
    """Every incident event has a matching audit entry, so neither can go missing unnoticed."""
    code = open_incident(officer, new_alert(), new_alert())["code"]
    step(officer, code, "start")
    with SessionLocal() as db:
        events = db.scalar(
            select(func.count()).select_from(IncidentEvent).join(IncidentEvent.incident)
            .where(Incident.code == code)
        )
    assert events == len(audit_trail(code)) == 4


# --- Notifications ------------------------------------------------------------------

def test_new_urgent_alerts_reach_the_people_who_act_on_them(officer, senior):
    before = {c: c.get("/api/alerts/notifications").json() for c in (officer, senior)}
    urgent, minor = new_alert(Priority.CRITICAL), new_alert(Priority.LOW)
    for client in (officer, senior):
        now = client.get("/api/alerts/notifications").json()
        assert now["unread"] == before[client]["unread"] + 2
        assert now["urgent"][0]["code"] == urgent
        assert minor not in [item["code"] for item in now["urgent"]]
        # A pop-up can be read by anybody who passes the screen.
        assert "Watch your back" not in str(now) and "AI reasoning" not in str(now)
    step(officer, urgent, "acknowledge")
    after = senior.get("/api/alerts/notifications").json()
    assert after["unread"] == before[senior]["unread"] + 1
    assert urgent not in [item["code"] for item in after["urgent"]]


def test_waiting_for_alerts_does_not_keep_a_session_alive(officer):
    from datetime import timedelta

    from app.core.config import get_settings
    from app.core.security import hash_token
    from app.models import UserSession

    token = hash_token(officer.cookies[get_settings().session_cookie_name])

    def last_seen(set_to=None):
        with SessionLocal() as db:
            session = db.scalar(select(UserSession).where(UserSession.token_hash == token))
            if set_to:
                session.last_seen_at = set_to
                db.commit()
            return session.last_seen_at

    away = {"X-Unattended": "1"}
    old = last_seen(utcnow() - timedelta(minutes=30))
    assert officer.get("/api/alerts/notifications", headers=away).status_code == 200
    assert last_seen() == old
    assert officer.get("/api/alerts/notifications").status_code == 200
    assert last_seen() > old
    last_seen(utcnow() - timedelta(minutes=61))
    assert officer.get("/api/alerts/notifications", headers=away).status_code == 401


# --- Read by one person, which is not a review ----------------------------------------

def unread(client) -> int:
    return client.get("/api/alerts/notifications").json()["unread"]


def read(client, **body) -> dict:
    reply = client.post("/api/alerts/read", json=body)
    assert reply.status_code == 200, reply.text
    return reply.json()


def listed(client, code: str) -> dict:
    return client.get("/api/alerts", params={"q": code}).json()["items"][0]


def test_reading_counts_for_one_person_only_and_survives_a_new_sign_in(sign_in, officer, other, senior):
    first, second = new_alert(), new_alert(Priority.LOW)
    everybody = (officer, other, senior)
    before = {client: unread(client) for client in everybody}
    assert all(listed(client, first)["unread"] for client in everybody)

    # Twice, as two open pages would. The answer already has the new number for the badge.
    assert read(officer, codes=[first])["unread"] == before[officer] - 1
    assert read(officer, codes=[first])["unread"] == before[officer] - 1
    assert not listed(officer, first)["unread"] and listed(officer, second)["unread"]
    for client in (other, senior):
        assert unread(client) == before[client]
        assert listed(client, first)["unread"]

    again = sign_in("officer")  # another browser
    assert unread(again) == before[officer] - 1
    officer.post("/api/auth/logout")
    assert unread(sign_in("officer")) == before[officer] - 1

    third = new_alert()
    assert unread(again) == before[officer]
    assert listed(again, third)["unread"]


def test_reading_changes_nothing_about_an_alert(officer, senior):
    code = new_alert(Priority.CRITICAL)
    step(senior, code, "assign", officer_id=user_id("officer"))

    def everything():
        # Without what looking at it has always written down: that it was looked at.
        alert = officer.get(f"/api/alerts/{code}").json()
        trail = [entry for entry in audit_trail(code) if entry[1] != "alert.viewed"]
        with SessionLocal() as db:
            row = db.scalar(select(Alert).where(Alert.code == code))
            return alert, trail, row.status, row.updated_at, row.assigned_to_id

    before = everything()
    assert before[0]["status"] == "pending" and before[0]["acknowledged"] is None
    read(officer, codes=[code])
    now = officer.get("/api/alerts/notifications").json()
    if now["newest"]:
        read(officer, raised_until=now["newest"])
    assert everything() == before
    # It still waits for a review, and its pop-up may still be on the screen.
    assert code in [item["code"] for item in
                    officer.get("/api/alerts/notifications").json()["urgent"]]
    step(officer, code, "acknowledge")


def test_marking_all_stops_at_what_was_counted(officer, other):
    new_alert()
    before = unread(other)
    counted = officer.get("/api/alerts/notifications").json()
    later = new_alert()
    after = read(officer, raised_until=counted["newest"])
    assert after["unread"] == 1 and listed(officer, later)["unread"]
    assert unread(other) == before + 1
    assert read(officer, raised_until=after["newest"])["unread"] == 0
    assert officer.get("/api/alerts/notifications").json()["newest"] is None


@pytest.mark.parametrize("body", [
    {}, {"codes": []}, {"codes": ["ALT-1"], "raised_until": "2026-12-30T10:00:00Z"},
    {"codes": ["ALT-1"] * 101}, {"raised_until": "2026-12-30T10:00:00"}, {"raised_until": "now"},
])
def test_unclear_requests_to_mark_as_read_are_refused(officer, body):
    assert officer.post("/api/alerts/read", json=body).status_code == 422


def test_an_analyst_has_no_read_status(sign_in):
    code = new_alert()
    analyst = sign_in("analyst")
    assert analyst.post("/api/alerts/read", json={"codes": [code]}).status_code == 403
    assert not listed(analyst, code)["unread"]
