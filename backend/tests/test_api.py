"""API behaviour: sign-in, role limits, dashboard figures, alert list and export."""

import csv
import io
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.db import SessionLocal
from app.models import AuditLog, User, UserSession
from tests.conftest import PASSWORD

PROTECTED = [
    "/api/auth/me", "/api/dashboard/overview", "/api/dashboard/activity", "/api/alerts",
    "/api/alerts/export.csv", "/api/alerts/ALT-2026-0001", "/api/system/health",
    "/api/recordings", "/api/recordings/upload-rules", "/api/recordings/REC-2026-0001",
    "/api/recordings/REC-2026-0001/audio", "/api/intelligence", "/api/officers", "/api/audit",
    "/api/incidents", "/api/incidents/INC-2026-0001",
]


def audit_actions(username: str) -> list[str]:
    with SessionLocal() as db:
        return list(db.scalars(
            select(AuditLog.action).join(User, User.id == AuditLog.user_id)
            .where(User.username == username).order_by(AuditLog.id)
        ))


# --- Sessions and access --------------------------------------------------------

@pytest.mark.parametrize("path", PROTECTED)
def test_requires_sign_in(anonymous, path):
    assert anonymous.get(path).status_code == 401


def test_liveness_is_public_and_minimal(anonymous):
    assert anonymous.get("/api/health").json() == {"status": "ok"}


def test_wrong_password_and_unknown_user_look_the_same(anonymous):
    wrong = anonymous.post("/api/auth/login", json={"username": "analyst", "password": "nope"})
    unknown = anonymous.post("/api/auth/login", json={"username": "ghost", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_spaces_copied_around_the_password_are_ignored(anonymous):
    for typed in (f" {PASSWORD}", f"{PASSWORD}  ", f"\t{PASSWORD}\n"):
        reply = anonymous.post("/api/auth/login", json={"username": "officer", "password": typed})
        assert reply.status_code == 200, repr(typed)
    inside = PASSWORD.replace("-", " - ", 1)
    for wrong in (inside, "   "):
        reply = anonymous.post("/api/auth/login", json={"username": "officer", "password": wrong})
        assert reply.status_code == 401, repr(wrong)


def test_password_that_really_has_outer_spaces_still_works():
    stored = hash_password(" spaced ")
    assert verify_password(" spaced ", stored)
    assert not verify_password("spaced", stored)


def test_session_cookie_is_protected_and_token_is_not_stored(anonymous):
    reply = anonymous.post(
        "/api/auth/login", json={"username": "Officer ", "password": PASSWORD}
    )
    header = reply.headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=strict" in header
    token = reply.cookies[get_settings().session_cookie_name]
    with SessionLocal() as db:
        assert token not in list(db.scalars(select(UserSession.token_hash)))
        assert PASSWORD not in db.scalar(
            select(User.password_hash).where(User.username == "officer")
        )


def test_logout_revokes_the_token_on_the_server(sign_in):
    client = sign_in("officer")
    token = client.cookies[get_settings().session_cookie_name]
    assert client.post("/api/auth/logout").status_code == 204
    client.cookies.set(get_settings().session_cookie_name, token)
    assert client.get("/api/auth/me").status_code == 401


def test_repeated_failures_lock_the_account(anonymous):
    attempt = {"username": "officer3", "password": "nope"}
    for _ in range(get_settings().max_failed_logins):
        assert anonymous.post("/api/auth/login", json=attempt).status_code == 401
    good = {"username": "officer3", "password": PASSWORD}
    assert anonymous.post("/api/auth/login", json=good).status_code == 429


def test_posts_from_other_origins_are_rejected(anonymous):
    reply = anonymous.post(
        "/api/auth/login", json={"username": "officer", "password": PASSWORD},
        headers={"Origin": "http://localhost:9999"},
    )
    assert reply.status_code == 403


def test_validation_errors_do_not_echo_the_password(anonymous):
    secret = "x" * 201
    reply = anonymous.post("/api/auth/login", json={"username": "officer", "password": secret})
    assert reply.status_code == 422
    assert secret not in reply.text


# --- Dashboard ------------------------------------------------------------------

def test_overview_figures_agree_with_each_other(sign_in):
    data = sign_in("officer").get("/api/dashboard/overview").json()
    kpis, trend = data["kpis"], data["trend"]
    total = kpis["total_alerts"]["value"]
    assert total > 0 and data["contains_demo_data"] is True
    assert data["trend_bucket"] == "day" and len(trend) == 30
    assert sum(point["total"] for point in trend) == total
    assert sum(item["total"] for item in data["categories"]) == total
    assert len(data["categories"]) == 7
    assert all(item["total"] for item in data["categories"]), "demo data must show every category"
    assert sum(p["high"] + p["critical"] for p in trend) == kpis["high_priority"]["value"]
    assert sum(kpis["pending_reviews"]["by_priority"].values()) == kpis["pending_reviews"]["value"]
    assert kpis["recordings_analyzed"]["value"] == data["processing"]["completed"]
    assert kpis["active_sessions"] == 0


def test_overview_matches_the_alert_table_for_every_filter(sign_in):
    client = sign_in("officer")
    for params in ({}, {"priority": "high"}, {"category": "emergency_distress"},
                   {"category": "prohibited_activity", "priority": "medium"}):
        overview = client.get("/api/dashboard/overview", params=params).json()
        table = client.get("/api/alerts", params=params).json()
        assert overview["kpis"]["total_alerts"]["value"] == table["total"]


def test_long_ranges_use_weekly_buckets_without_losing_alerts(sign_in):
    client = sign_in("officer")
    today = client.get("/api/dashboard/overview").json()["range"]["end"]
    params = {"start": "2026-01-01" if today >= "2026-01-01" else today, "end": today}
    data = client.get("/api/dashboard/overview", params=params).json()
    assert data["trend_bucket"] == "week"
    assert sum(p["total"] for p in data["trend"]) == data["kpis"]["total_alerts"]["value"]


def test_comparison_is_withheld_when_history_is_too_short(sign_in):
    client = sign_in("officer")
    today = date.fromisoformat(client.get("/api/dashboard/overview").json()["range"]["end"])

    def previous(days: int):
        params = {"start": str(today - timedelta(days=days - 1)), "end": str(today)}
        data = client.get("/api/dashboard/overview", params=params).json()
        return data["kpis"]["total_alerts"]["previous"]

    assert isinstance(previous(30), int)  # demo history covers about 90 days
    assert previous(90) is None


def test_bad_ranges_are_rejected(sign_in):
    client = sign_in("officer")
    backwards = {"start": "2026-02-01", "end": "2026-01-01"}
    too_long = {"start": "2020-01-01", "end": "2026-01-01"}
    for params in (backwards, too_long, {"category": "nonsense"}):
        assert client.get("/api/dashboard/overview", params=params).status_code == 422


def test_activity_is_newest_first(sign_in):
    items = sign_in("officer").get("/api/dashboard/activity", params={"limit": 20}).json()
    times = [item["created_at"] for item in items]
    assert len(items) == 20 and times == sorted(times, reverse=True)


# --- Alerts ---------------------------------------------------------------------

def test_pages_do_not_overlap(sign_in):
    client = sign_in("officer")
    pages = [client.get("/api/alerts", params={"page": n, "page_size": 5}).json() for n in (1, 2)]
    codes = [row["code"] for page in pages for row in page["items"]]
    assert len(codes) == len(set(codes)) == 10


def test_priority_sort_puts_critical_first(sign_in):
    rows = sign_in("officer").get(
        "/api/alerts", params={"sort": "priority", "page_size": 100}
    ).json()["items"]
    order = ["critical", "high", "medium", "low"]
    ranks = [order.index(row["priority"]) for row in rows]
    assert ranks == sorted(ranks)


def test_search_matches_text_and_treats_wildcards_literally(sign_in):
    client = sign_in("officer")
    everything = client.get("/api/alerts").json()["total"]
    found = client.get("/api/alerts", params={"q": "WORKSHOP SIDE"}).json()
    assert 0 < found["total"] < everything
    assert client.get("/api/alerts", params={"q": "%"}).json()["total"] == 0


def test_detail_explains_the_alert_and_is_audited(sign_in):
    client = sign_in("superintendent")
    code = client.get("/api/alerts").json()["items"][0]["code"]
    detail = client.get(f"/api/alerts/{code}").json()
    assert detail["evidence"] and detail["reasoning"]
    assert detail["requires_human_review"] is True
    assert detail["actions"][0]["action"] == "created"
    assert "alert.viewed" in audit_actions("superintendent")
    assert client.get("/api/alerts/ALT-0000-0000").status_code == 404


def test_administrators_never_receive_conversation_text(sign_in):
    officer, admin = sign_in("officer"), sign_in("admin")
    code = officer.get("/api/alerts").json()["items"][0]["code"]
    evidence = officer.get(f"/api/alerts/{code}").json()["evidence"]

    for path in ("alerts", f"alerts/{code}", "alerts/export.csv", "recordings", "intelligence",
                 "dashboard/overview", "dashboard/activity", "live"):
        reply = admin.get(f"/api/{path}")
        assert reply.status_code == 403 and evidence not in reply.text, path
    report = admin.get("/api/reports")
    assert report.status_code == 200 and evidence not in report.text
    assert all(row["title"] is None for row in report.json()["incidents"])


def test_export_matches_the_table_and_leaves_out_conversation_text(sign_in):
    assert sign_in("officer").get("/api/alerts/export.csv").status_code == 403
    client = sign_in("analyst")
    params = {"priority": "high"}
    reply = client.get("/api/alerts/export.csv", params=params)
    assert reply.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(reply.text.lstrip("\ufeff"))))
    table = client.get("/api/alerts", params={**params, "page_size": 100}).json()
    assert [r["Alert ID"] for r in rows] == [r["code"] for r in table["items"]]
    assert {r["Data type"] for r in rows} == {"DEMO DATA"}
    assert table["items"][0]["evidence"] not in reply.text
    assert "alerts.exported" in audit_actions("analyst")


# --- System ---------------------------------------------------------------------

def test_health_reports_missing_parts_honestly(sign_in):
    data = sign_in("officer").get("/api/system/health").json()
    parts = {item["key"]: item["status"] for item in data["components"]}
    assert parts["database"] == parts["storage"] == "operational"
    assert parts["analysis"] == "not_configured"
    assert data["status"] == "degraded"
