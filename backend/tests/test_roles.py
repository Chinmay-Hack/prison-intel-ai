"""Four roles, their facilities and their accounts. Everything is asked of the API directly."""

import pytest
from conftest import PASSWORD, station
from fastapi.testclient import TestClient
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect
from test_reviews import NOTE, new_alert, open_incident, settle, step, user_id

from app.core.permissions import ROLE_DEFINITIONS
from app.core.security import hash_password
from app.db import SessionLocal, utcnow
from app.main import app
from app.models import (
    Alert, AlertRead, AuditLog, Category, Facility, LiveFeedSession, Priority, Recording, Role, SessionStatus,
    Telephone, User,
)
from app.services import category_policy, facilities, telephones

ROLES = ("admin", "superintendent", "officer", "analyst")
GOOD = "Blue-Kettle-42"


# --- What each role may ask for -----------------------------------------------------

# Every address that reads, with the roles that may. Anything else must be a 403.
READS = {
    "dashboard/admin": {"admin"},
    "dashboard/superintendent": {"superintendent"},
    "dashboard/officer": {"officer"},
    "dashboard/analyst": {"analyst"},
    "dashboard/overview": {"superintendent", "officer", "analyst"},
    "dashboard/activity": {"superintendent", "officer"},
    "users": {"admin"},
    "users/roles": {"admin"},
    "settings": {"admin"},
    "settings/retention/preview?days=365": {"admin"},
    "audit": {"admin"},
    "telephones": set(ROLES),
    "telephones/next-code": {"admin"},
    "telephones/PHONE-001": {"superintendent", "officer", "analyst"},
    "facilities": set(ROLES),
    "recordings": {"superintendent", "officer", "analyst"},
    "recordings/REC-2026-0001": {"superintendent", "officer", "analyst"},
    "recordings/upload-rules": {"officer"},
    "live": {"superintendent", "officer"},
    "live/load": {"superintendent", "officer"},
    "live/sources": {"officer"},
    "intelligence": {"superintendent", "analyst"},
    "intelligence/engine": set(ROLES),
    "system/health": set(ROLES),
    "system/load": {"admin"},
    "alerts": {"superintendent", "officer", "analyst"},
    "alerts/notifications": {"superintendent", "officer"},
    "alerts/export.csv": {"superintendent", "analyst"},
    "incidents": {"superintendent", "officer", "analyst"},
    "officers": {"superintendent"},
    "reports": {"admin", "superintendent", "analyst"},
    "reports/telephones.csv": {"admin", "superintendent", "analyst"},
    "reports/officers.csv": {"admin", "superintendent"},
    "analysis/patterns": {"analyst"},
    "findings": {"superintendent", "officer", "analyst"},
    "findings/recipients": {"analyst"},
}
WRITES = {
    "users": {"admin"}, "users/1/deactivate": {"admin"}, "users/1/password": {"admin"},
    "telephones": {"admin"}, "telephones/bulk": {"admin"}, "facilities": {"admin"},
    "settings/retention": {"admin"}, "settings/security": {"admin"},
    "settings/categories": {"admin"}, "settings/retention/run": {"admin"},
    "intelligence/engine/check": {"admin"},
    "recordings": {"officer"}, "live": {"officer"}, "live/calls": {"officer"},
    "alerts/read": {"superintendent", "officer"}, "incidents": {"officer"}, "findings": {"analyst"},
}


def test_every_address_answers_only_the_roles_it_is_for(sign_in, anonymous):
    for name in ROLES:
        client = sign_in(name)
        for path, allowed in READS.items():
            code = client.get(f"/api/{path}").status_code
            assert code == (200 if name in allowed else 403), (name, path, code)
        for path, allowed in WRITES.items():
            code = client.post(f"/api/{path}", json={}).status_code
            # An empty body is refused as well, but only after the role was accepted.
            assert (code == 403) == (name not in allowed or path == "users/1/deactivate"
                                     and user_id(name) == 1), (name, path, code)
    for path in READS:
        assert anonymous.get(f"/api/{path}").status_code == 401, path
    for path in WRITES:
        assert anonymous.post(f"/api/{path}", json={}).status_code == 401, path


def test_no_address_is_missing_from_the_role_tests(anonymous):
    """A new address must be added to a list above, or be covered by the tests named here."""
    elsewhere = ("/api/health", "/api/auth/", "/api/profile", "/api/system/", "/api/analysis/incidents",
                 "/api/intelligence/")
    known = {f"/api/{path.split('?')[0]}" for path in (*READS, *WRITES)}
    paths = anonymous.get("/api/openapi.json").json()["paths"]
    missing = [p for p in paths if "{" not in p and p not in known and not p.startswith(elsewhere)]
    assert missing == []


def test_no_two_roles_are_alike():
    rights = [frozenset(role["permissions"]) for role in ROLE_DEFINITIONS.values()]
    for one in rights:
        for other in rights:
            assert one is other or (one - other and other - one)


def test_the_administrator_is_not_an_operational_officer(sign_in):
    code, admin = new_alert(), sign_in("admin")
    for name, body in {"acknowledge": {}, "assign": {"officer_id": user_id("officer")},
                       "remarks": {"body": NOTE}, "finding": {"verdict": "confirmed", "note": NOTE},
                       "escalate": {"reason": NOTE}, "resolve": {"note": NOTE},
                       "reopen": {"reason": NOTE}}.items():
        step(admin, code, name, expect=403, **body)


# --- Who does which step ------------------------------------------------------------

def test_the_superintendent_assigns_and_decides_but_does_not_do_the_review(sign_in):
    officer, senior = sign_in("officer"), sign_in("superintendent")
    code = new_alert()
    step(senior, code, "acknowledge", expect=403)
    step(senior, code, "escalate", expect=403, reason=NOTE)
    step(senior, code, "finding", expect=403, verdict="confirmed", note=NOTE)
    for person in ("superintendent", "admin", "analyst"):
        step(senior, code, "assign", expect=422, officer_id=user_id(person))
    step(senior, code, "assign", officer_id=user_id("officer"))
    step(officer, code, "acknowledge")
    step(officer, code, "escalate", reason=NOTE)
    step(officer, code, "resolve", expect=403, note=NOTE)
    step(senior, code, "finding", verdict="confirmed", note=NOTE)
    assert step(senior, code, "resolve", note=NOTE)["status"] == "resolved"
    assert senior.post("/api/incidents", json={"title": "Mine", "alert_codes": [new_alert()]}).status_code == 403


def test_officers_see_only_the_incidents_they_work_on(sign_in):
    officer, other = sign_in("officer"), sign_in("officer2")
    senior = sign_in("superintendent")
    alert = new_alert()
    code = open_incident(officer, alert, title="Quiet matter")["code"]
    assert other.get(f"/api/incidents/{code}").status_code == 404
    assert "Quiet matter" not in other.get("/api/incidents?page_size=50").text
    assert "Quiet matter" not in other.get(f"/api/alerts/{alert}").text
    assert senior.get(f"/api/incidents/{code}").status_code == 200
    step(senior, alert, "assign", officer_id=user_id("officer2"))
    assert other.get(f"/api/incidents/{code}").status_code == 200


def test_new_doubts_withdraw_a_closure_request(sign_in):
    officer, senior = sign_in("officer"), sign_in("superintendent")
    alert = new_alert()
    code = open_incident(officer, alert)["code"]
    step(officer, code, "start")
    settle(officer, alert)
    step(officer, code, "closure", note=NOTE)
    refused = officer.post(f"/api/incidents/{code}/alerts", json={"alert_codes": [new_alert()]})
    assert refused.status_code == 409  # nothing changes while the superintendent decides
    step(officer, alert, "reopen", reason="Heard something new")
    seen = step(senior, code, "resolve", expect=409, note=NOTE)
    assert "asked" in seen["detail"]
    events = officer.get(f"/api/incidents/{code}").json()["events"]
    assert events[-1]["event"] == "returned" and alert in events[-1]["note"]


# --- Facilities ---------------------------------------------------------------------

@pytest.fixture(scope="module")
def two_prisons():
    """Two facilities with a telephone, and one person of each role in the first of them."""
    with SessionLocal() as db:
        here, there = (facilities.add(db, name, "", True) for name in ("Fictional Here", "Fictional There"))
        db.commit()
        codes = {"here": here.code, "there": there.code}
        for name in ("superintendent", "officer", "analyst"):
            role = db.scalar(select(Role).where(Role.name == name))
            for place, facility in (("here", here), ("there", there)):
                db.add(User(username=f"{name}-{place}", full_name=f"{name.title()} {place.title()}",
                            role=role, password_hash=hash_password(PASSWORD), facilities=[facility]))
        db.commit()
        for key, facility in (("phone_here", here), ("phone_there", there)):
            codes[key] = station(prison=facility.name, facility_id=facility.id)
    return codes


def alert_at(phone_code: str, category: Category = Category.THREATENING_STATEMENT) -> str:
    code = new_alert()
    with SessionLocal() as db:
        phone = telephones.find(db, phone_code)
        alert = db.scalar(select(Alert).where(Alert.code == code))
        alert.category = category
        alert.recording.telephone_id, alert.recording.facility_id = phone.id, phone.facility_id
        db.commit()
    return code


@pytest.mark.parametrize("name", ["superintendent", "officer", "analyst"])
def test_records_of_another_facility_do_not_exist(sign_in, two_prisons, name):
    client = sign_in(f"{name}-here")
    mine, foreign = alert_at(two_prisons["phone_here"]), alert_at(two_prisons["phone_there"])
    recording = foreign.replace("ALT", "REC")
    assert client.get(f"/api/alerts/{mine}").status_code == 200
    assert client.get(f"/api/recordings/{mine.replace('ALT', 'REC')}").status_code == 200
    for path in (f"alerts/{foreign}", f"recordings/{recording}", f"recordings/{recording}/audio",
                 f"telephones/{two_prisons['phone_there']}", "alerts/ALT-2026-0001",
                 "recordings/REC-2026-0001", "recordings/REC-2026-0001/audio"):
        assert client.get(f"/api/{path}").status_code == 404, path
    for path in ("alerts?page_size=100", "recordings?page_size=100", "telephones", "facilities",
                 "findings", "incidents", "dashboard/overview",
                 "reports" if name != "officer" else "alerts",
                 "alerts/export.csv" if name != "officer" else "alerts",
                 "intelligence" if name != "officer" else "alerts"):
        text = client.get(f"/api/{path}").text
        for secret in (foreign, recording, two_prisons["phone_there"], "Fictional There",
                       "PHONE-001", "Demo Facility"):
            assert secret not in text, (path, secret)
    # Asking for the other place by name changes nothing.
    asked = client.get("/api/alerts", params={"telephone": two_prisons["phone_there"]}).json()
    assert asked["total"] == 0
    assert client.get("/api/alerts", params={"facility": two_prisons["there"]}).json()["total"] == 0
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog).where(
            AuditLog.action == "access.refused", AuditLog.entity_id == foreign,
            AuditLog.user_id == user_id(f"{name}-here"))) is not None


def test_notifications_stay_inside_the_facility(sign_in, two_prisons):
    code = alert_at(two_prisons["phone_here"])
    for name in ("officer", "superintendent"):
        for place, expected in (("here", True), ("there", False)):
            urgent = sign_in(f"{name}-{place}").get("/api/alerts/notifications").json()["urgent"]
            assert (code in [item["code"] for item in urgent]) == expected, (name, place)


def test_alerts_of_another_facility_cannot_be_marked_as_read(sign_in, two_prisons):
    code = alert_at(two_prisons["phone_here"])
    here, there = sign_in("officer-here"), sign_in("officer-there")
    # The answer is the same as for a code that does not exist, and nothing is stored.
    assert there.post("/api/alerts/read", json={"codes": [code]}).json() == there.post(
        "/api/alerts/read", json={"codes": ["ALT-NONE"]}).json()
    there.post("/api/alerts/read", json={"raised_until": utcnow().isoformat()})
    with SessionLocal() as db:
        alert_id = db.scalar(select(Alert.id).where(Alert.code == code))
        assert db.scalars(select(AlertRead).where(AlertRead.alert_id == alert_id)).all() == []
    assert here.get("/api/alerts", params={"q": code}).json()["items"][0]["unread"]


def test_steps_on_another_facility_are_refused(sign_in, two_prisons):
    officer, senior = sign_in("officer-here"), sign_in("superintendent-here")
    mine, foreign = alert_at(two_prisons["phone_here"]), alert_at(two_prisons["phone_there"])
    for client, name, body in ((officer, "acknowledge", {}), (officer, "escalate", {"reason": NOTE}),
                               (senior, "assign", {"officer_id": user_id("officer-here")}),
                               (senior, "remarks", {"body": NOTE})):
        step(client, foreign, name, expect=404, **body)
    # Work can only go to somebody who works there.
    step(senior, mine, "assign", expect=422, officer_id=user_id("officer-there"))
    assert "Officer There" not in [o["full_name"] for o in senior.get("/api/officers").json()]
    mixed = officer.post("/api/incidents", json={"title": "Mixed", "alert_codes": [mine, foreign]})
    assert mixed.status_code == 404
    # An incident that spans both places is hidden from people of only one of them.
    everywhere = sign_in("officer")
    code = open_incident(everywhere, mine, foreign, title="Spans both")["code"]
    assert senior.get(f"/api/incidents/{code}").status_code == 404
    assert "Spans both" not in senior.get(f"/api/alerts/{mine}").text


def test_calls_of_another_facility_are_out_of_reach(sign_in, two_prisons):
    officer = sign_in("officer-here")
    for path in ("live", "live/calls"):
        body = {"telephone_code": two_prisons["phone_there"], "scenario": "A"}
        assert officer.post(f"/api/{path}", json=body).status_code == 404, path
    assert officer.post(f"/api/telephones/{two_prisons['phone_there']}/feed",
                        json={"connected": False}).status_code == 404
    with SessionLocal() as db:
        phone = telephones.find(db, two_prisons["phone_there"])
        call = LiveFeedSession(code="LIVE-ELSEWHERE", name="Elsewhere", source="simulated_live", authorization_reference="TEST", telephone_id=phone.id,
                               status=SessionStatus.ENDED, started_at=utcnow())
        db.add(call)
        db.commit()
        assert call.facility_id == phone.facility_id  # noted without the caller's help
    for path in ("", "/joining", "/sound?start=0&seconds=1"):
        assert officer.get(f"/api/live/LIVE-ELSEWHERE{path}").status_code == 404, path
    for name in ("pause", "resume", "stop", "joining/prison"):
        assert officer.post(f"/api/live/LIVE-ELSEWHERE/{name}").status_code == 404, name
    with pytest.raises(WebSocketDisconnect), officer.websocket_connect("/api/live/LIVE-ELSEWHERE/stream") as ws:
        ws.receive_json()
    assert "LIVE-ELSEWHERE" not in officer.get("/api/live").text
    assert "LIVE-ELSEWHERE" in sign_in("officer-there").get("/api/live").text


def test_a_telephone_that_moves_does_not_take_its_history_along(sign_in, two_prisons):
    code = alert_at(two_prisons["phone_here"])
    with SessionLocal() as db:
        phone = telephones.find(db, two_prisons["phone_here"])
        old = phone.facility_id
        phone.facility_id = db.scalar(select(Facility.id).where(Facility.code == two_prisons["there"]))
        db.commit()
    try:
        assert sign_in("officer-here").get(f"/api/alerts/{code}").status_code == 200
        assert sign_in("officer-there").get(f"/api/alerts/{code}").status_code == 404
    finally:
        with SessionLocal() as db:
            telephones.find(db, two_prisons["phone_here"]).facility_id = old
            db.commit()


# --- Accounts -----------------------------------------------------------------------

def new_account(admin, username: str, role: str = "officer", **changes) -> dict:
    body = {"username": username, "full_name": f"Person {username.title()}", "role": role,
            "all_facilities": True, "password": GOOD, "confirm_password": GOOD} | changes
    reply = admin.post("/api/users", json=body)
    assert reply.status_code == 201, reply.text
    assert GOOD not in reply.text
    return reply.json()


def test_a_new_account_must_choose_its_own_password_first(sign_in):
    admin = sign_in("admin")
    account = new_account(admin, "newcomer")
    with TestClient(app) as client:
        signed = client.post("/api/auth/login", json={"username": "newcomer", "password": GOOD})
        assert signed.json()["must_change_password"] is True
        for path in ("alerts", "recordings", "live", "dashboard/officer", "telephones"):
            assert client.get(f"/api/{path}").status_code == 403, path
        own = "Green-Ladder-77"
        assert client.post("/api/profile/password", json={
            "current_password": GOOD, "new_password": own, "confirm_password": own}).status_code == 204
        client.post("/api/auth/login", json={"username": "newcomer", "password": own})
        assert client.get("/api/dashboard/officer").status_code == 200
        # Switching the account off works at once.
        assert admin.post(f"/api/users/{account['id']}/deactivate").json()["is_active"] is False
        assert client.get("/api/dashboard/officer").status_code == 401
        assert client.post("/api/auth/login", json={"username": "newcomer", "password": own}).status_code == 401
    with SessionLocal() as db:
        entries = db.scalars(select(AuditLog).where(AuditLog.entity_id == "newcomer")).all()
        assert {"user.created", "user.deactivated"} <= {e.action for e in entries}
        assert not any(GOOD in str(e.detail) or own in str(e.detail) for e in entries)


def test_a_new_role_takes_effect_at_once(sign_in, two_prisons):
    admin = sign_in("admin")
    with TestClient(app) as client:
        person = client.post("/api/auth/login", json={"username": "officer-there", "password": PASSWORD}).json()
        assert client.get("/api/dashboard/officer").status_code == 200
        body = {"full_name": "Officer There", "role": "analyst", "all_facilities": False,
                "facility_codes": [two_prisons["there"]]}
        changed = admin.patch(f"/api/users/{person['id']}", json=body)
        assert changed.status_code == 200 and changed.json()["role"] == "analyst"
        assert client.get("/api/dashboard/officer").status_code == 401  # signed out
        client.post("/api/auth/login", json={"username": "officer-there", "password": PASSWORD})
        assert client.get("/api/dashboard/officer").status_code == 403
        assert client.get("/api/dashboard/analyst").status_code == 200
    admin.patch(f"/api/users/{person['id']}", json=body | {"role": "officer"})


@pytest.mark.parametrize("name", ROLES)
def test_nobody_can_raise_their_own_rights(sign_in, name):
    client, me = sign_in(name), user_id(name)
    body = {"full_name": "Somebody Else", "role": "administrator", "all_facilities": True}
    before = client.get("/api/auth/me").json()
    assert client.patch(f"/api/users/{me}", json=body).status_code == 403
    for path in ("deactivate", "activate"):
        assert client.post(f"/api/users/{me}/{path}").status_code == 403
    assert client.post(f"/api/users/{me}/password",
                       json={"password": GOOD, "confirm_password": GOOD}).status_code == 403
    details = {"full_name": before["full_name"], "designation": "", "email": "", "phone": ""}
    for extra in ({"role": "administrator"}, {"all_facilities": True}, {"is_active": True}):
        assert client.patch("/api/profile", json=details | extra).status_code == 422
    assert client.get("/api/auth/me").json() == before


def test_account_details_are_checked(sign_in, two_prisons):
    admin = sign_in("admin")
    new_account(admin, "first.person")
    good = {"username": "second.person", "full_name": "Second Person", "role": "officer",
            "all_facilities": True, "password": GOOD, "confirm_password": GOOD}
    for wrong, status in (
        ({"username": "first.person"}, 409), ({"username": "FIRST.person"}, 409),
        ({"username": "no spaces"}, 422), ({"username": "a"}, 422),
        ({"full_name": "Person First.Person"}, 409), ({"role": "governor"}, 422),
        ({"all_facilities": False}, 422), ({"all_facilities": False, "facility_codes": ["NOPE"]}, 422),
        ({"password": "short", "confirm_password": "short"}, 422),
        ({"confirm_password": "Different-9"}, 422), ({"is_active": True}, 422),
        ({"password": "Second-Person-9!", "confirm_password": "Second-Person-9!"}, 422),
    ):
        reply = admin.post("/api/users", json=good | wrong)
        assert reply.status_code == status, (wrong, reply.text)
        assert good["password"] not in reply.text
    listed = admin.get("/api/users")
    assert "password_hash" not in listed.text and "second.person" not in listed.text


def test_a_forgotten_password_is_replaced_and_ends_sessions(sign_in):
    admin = sign_in("admin")
    account = new_account(admin, "forgetful")
    with TestClient(app) as client:
        client.post("/api/auth/login", json={"username": "forgetful", "password": GOOD})
        other = "Quiet-Harbour-19"
        path = f"/api/users/{account['id']}/password"
        assert admin.post(path, json={"password": GOOD, "confirm_password": GOOD}).status_code == 422
        reply = admin.post(path, json={"password": other, "confirm_password": other})
        assert reply.status_code == 200 and reply.json()["must_change_password"] is True
        assert client.get("/api/auth/me").status_code == 401


# --- Settings -----------------------------------------------------------------------

def test_sign_in_limits_and_priorities_can_be_set_within_bounds(sign_in):
    admin = sign_in("admin")
    limits = admin.get("/api/settings").json()["security"]
    try:
        for wrong in ({"max_failed_logins": 100}, {"session_hours": 0}, {"lockout_minutes": 0}):
            assert admin.post("/api/settings/security", json=limits | wrong).status_code == 422
        saved = admin.post("/api/settings/security", json=limits | {"max_failed_logins": 3}).json()
        assert saved["security"]["max_failed_logins"] == 3
        new_account(admin, "clumsy")
        with TestClient(app) as client:
            codes = [client.post("/api/auth/login", json={"username": "clumsy", "password": "x"}).status_code
                     for _ in range(4)]
        assert codes == [401, 401, 401, 429]
        admin.post("/api/settings/categories", json={"lowest": {"abusive_language": "high"}})
        with SessionLocal() as db:
            raised = category_policy.at_least(db, Category.ABUSIVE_LANGUAGE, Priority.LOW)
            kept = category_policy.at_least(db, Category.ABUSIVE_LANGUAGE, Priority.CRITICAL)
            assert (raised, kept) == (Priority.HIGH, Priority.CRITICAL)  # it can only go up
    finally:
        admin.post("/api/settings/security", json=limits)
        admin.post("/api/settings/categories", json={"lowest": {"abusive_language": "low"}})
    with SessionLocal() as db:
        names = set(db.scalars(select(AuditLog.action).where(AuditLog.action.like("settings.%"))))
    assert {"settings.security_changed", "settings.categories_changed"} <= names


# --- The analyst's work ---------------------------------------------------------------

def test_a_finding_reaches_the_person_it_is_for_and_nobody_else(sign_in, two_prisons):
    analyst, senior = sign_in("analyst-here"), sign_in("superintendent-here")
    alert, foreign = alert_at(two_prisons["phone_here"]), alert_at(two_prisons["phone_there"])
    people = {p["full_name"]: p["id"] for p in analyst.get("/api/findings/recipients").json()}
    assert "Officer Here" in people and "Officer There" not in people and "Analyst Here" not in people
    body = {"title": "Same wording twice", "body": "Two calls used the same expression.",
            "recipient_id": people["Officer Here"], "alert_codes": [alert]}
    for wrong in ({"alert_codes": [foreign]}, {"alert_codes": []},
                  {"recipient_id": user_id("officer-there")}, {"recipient_id": user_id("admin")}):
        assert analyst.post("/api/findings", json=body | wrong).status_code == 422, wrong
    before = sign_in("officer").get(f"/api/alerts/{alert}").json()
    sent = analyst.post("/api/findings", json=body)
    assert sent.status_code == 201 and sent.json()["can_answer"] is False
    path = f"/api/findings/{sent.json()['code']}"
    officer = sign_in("officer-here")
    assert officer.get(path).json()["body"] == body["body"]
    for name, status in (("officer", 404), ("superintendent-there", 404), ("analyst", 404), ("admin", 403)):
        assert sign_in(name).get(path).status_code == status, name
    assert analyst.post(f"{path}/answer", json={"body": NOTE}).status_code == 403
    assert officer.post(f"{path}/answer", json={"body": "Will look into it."}).json()["answered_by"]
    assert senior.get(path).json()["answer"] == "Will look into it."
    assert senior.post(f"{path}/answer", json={"body": NOTE}).status_code == 409
    assert sign_in("officer").get(f"/api/alerts/{alert}").json() == before  # nothing else changed


def test_patterns_and_comparison(sign_in, two_prisons):
    analyst, officer = sign_in("analyst-here"), sign_in("officer-here")
    codes = [alert_at(two_prisons["phone_here"], Category.ABUSIVE_LANGUAGE) for _ in range(3)]
    alert_at(two_prisons["phone_there"], Category.ABUSIVE_LANGUAGE)
    found = analyst.get("/api/analysis/patterns", params={"category": "abusive_language"}).json()
    [row] = found["recurring"]
    assert row["telephone_code"] == two_prisons["phone_here"] and row["conversations"] == 3
    assert found["alerts"] == 3 == sum(map(sum, found["by_hour"]))
    one = open_incident(officer, codes[0], title="First")["code"]
    two = open_incident(officer, codes[1], title="Second")["code"]
    same = analyst.get("/api/analysis/incidents", params={"code": [one, two]}).json()
    assert same["shared_telephones"] == [two_prisons["phone_here"]]
    assert same["shared_categories"] == ["abusive_language"]
    assert analyst.get("/api/analysis/incidents", params={"code": [one]}).status_code == 422
    assert officer.get("/api/analysis/incidents", params={"code": [one, two]}).status_code == 403
    assert sign_in("superintendent").get("/api/analysis/incidents", params={"code": [one, two]}).status_code == 403
    listed = analyst.get("/api/recordings", params={
        "category": "abusive_language", "facility": two_prisons["here"], "page_size": 50,
        "start": str(utcnow().date()), "telephone": two_prisons["phone_here"]}).json()
    assert {item["code"] for item in listed["items"]} == {c.replace("ALT", "REC") for c in codes}


def test_the_dashboards_count_what_is_there(sign_in, two_prisons):
    senior, officer = sign_in("superintendent-here"), sign_in("officer-here")
    before, mine = senior.get("/api/dashboard/superintendent").json(), officer.get("/api/dashboard/officer").json()
    assert [f["name"] for f in before["facilities"]] == ["Fictional Here"]
    code = alert_at(two_prisons["phone_here"])
    alert_at(two_prisons["phone_there"])
    after = senior.get("/api/dashboard/superintendent").json()
    assert after["open_alerts"] == before["open_alerts"] + 1
    assert after["facilities"][0]["unassigned_alerts"] == before["facilities"][0]["unassigned_alerts"] + 1
    step(senior, code, "assign", officer_id=user_id("officer-here"))
    now = officer.get("/api/dashboard/officer").json()
    assert now["to_acknowledge"] == mine["to_acknowledge"] + 1
    names = {item["actor"] for item in officer.get("/api/dashboard/activity?limit=50").json()}
    assert names <= {"Officer Here"}
    admin = sign_in("admin").get("/api/dashboard/admin").json()
    assert {r["role"] for r in admin["roles"]} == set(ROLE_DEFINITIONS)
    assert admin["security"]["refused"] > 0 and admin["signed_in"] >= 1
