"""Changing your own password: who may, which passwords, and what is left behind."""

import itertools
import logging
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.db import SessionLocal, utcnow
from app.main import app
from app.models import AuditLog, Role, User

OLD, NEW = "old-Test-secret-1", "River!Lantern-482"
_numbers = itertools.count(1)


def change(client, current=OLD, new=NEW, confirm=None, **more):
    return client.post("/api/profile/password", json={
        "current_password": current, "new_password": new,
        "confirm_password": new if confirm is None else confirm, **more,
    })


def login(username, password) -> TestClient:
    client = TestClient(app)
    client.reply = client.post("/api/auth/login", json={"username": username, "password": password})
    return client


def account(username) -> User:
    with SessionLocal() as db:
        return db.scalar(select(User).where(User.username == username))


def entries(username) -> list[AuditLog]:
    with SessionLocal() as db:
        return list(db.scalars(select(AuditLog).where(
            AuditLog.entity_id == username, AuditLog.action == "profile.password_changed"
        ).order_by(AuditLog.id)))


@pytest.fixture
def officer():
    """A new account each time, so no other test loses its password."""
    name = f"keeper{next(_numbers)}"
    with SessionLocal() as db:
        db.add(User(username=name, full_name=f"Lakshmi Testcase {name}", is_demo=True,
                    role_id=db.scalar(select(Role.id).where(Role.name == "analyst")),
                    password_hash=hash_password(OLD)))
        db.commit()
    yield name
    with SessionLocal() as db:
        db.scalar(select(User).where(User.username == name)).is_active = False
        db.commit()


def test_needs_sign_in(anonymous):
    assert change(anonymous).status_code == 401


def test_new_password_works_and_the_old_one_does_not(officer):
    client = login(officer, OLD)
    before = account(officer)
    reply = change(client)
    assert reply.status_code == 204 and reply.content == b""
    after = account(officer)
    assert after.password_hash.startswith("$argon2") and NEW not in after.password_hash
    assert verify_password(NEW, after.password_hash)
    assert (after.role_id, after.is_active) == (before.role_id, before.is_active)
    assert login(officer, OLD).reply.status_code == 401
    assert login(officer, NEW).reply.status_code == 200


def test_every_session_of_the_officer_ends_and_no_other(officer, sign_in):
    here, elsewhere, other = login(officer, OLD), login(officer, OLD), sign_in("officer")
    token = here.cookies[get_settings().session_cookie_name]
    reply = change(here)
    assert 'Max-Age=0' in reply.headers["set-cookie"]
    here.cookies.set(get_settings().session_cookie_name, token)  # a copied cookie is worth nothing
    assert here.get("/api/auth/me").status_code == 401
    assert elsewhere.get("/api/auth/me").status_code == 401
    assert other.get("/api/auth/me").status_code == 200
    assert entries(officer)[-1].detail == {"sessions_ended": 2}


def test_wrong_current_password_changes_nothing(officer):
    client = login(officer, OLD)
    before = account(officer).password_hash
    reply = change(client, current="not-the-password")
    assert reply.status_code == 400 and "current password" in reply.json()["detail"]
    assert account(officer).password_hash == before
    assert client.get("/api/auth/me").status_code == 200
    entry = entries(officer)[-1]
    assert not entry.success and entry.detail == {"reason": "wrong_current_password"}


def test_guessing_the_current_password_locks_the_account(officer):
    client = login(officer, OLD)
    for _ in range(get_settings().max_failed_logins):
        assert change(client, current="guess").status_code == 400
    assert change(client).status_code == 429
    assert login(officer, OLD).reply.status_code == 429
    with SessionLocal() as db:
        db.scalar(select(User).where(User.username == officer)).locked_until = \
            utcnow() - timedelta(seconds=1)
        db.commit()
    assert change(client).status_code == 204


@pytest.mark.parametrize("new, words", [
    ("Short!1a", "12 characters"), ("river!lantern-482", "capital"), ("RIVER!LANTERN-482", "small"),
    ("River!Lantern-xyz", "number"), ("RiverLantern4829", "symbol"),
    (" River!Lantern-482", "space"), ("River!\tLantern-482", "hidden"),
    ("My-Lakshmi!River-48", "name or username"), ("River-Password!48", "easy to guess"),
    ("Aa1!Aa1!Aa1!Aa1!", "easy to guess"), (OLD, "different"),
])
def test_weak_passwords_are_refused(officer, new, words):
    client = login(officer, OLD)
    reply = change(client, new=new)
    assert reply.status_code == 422 and words in reply.json()["detail"]
    assert verify_password(OLD, account(officer).password_hash)


def test_username_may_not_be_in_it(officer):
    reply = change(login(officer, OLD), new=f"River!{officer.upper()}-48x")
    assert reply.status_code == 422 and "username" in reply.json()["detail"]


def test_confirmation_must_match(officer):
    reply = change(login(officer, OLD), confirm=NEW + "x")
    assert reply.status_code == 422 and "not the same" in reply.json()["detail"]


@pytest.mark.parametrize("extra", [{"username": "admin"}, {"user_id": 1}, {"id": 1}])
def test_another_account_cannot_be_named(officer, extra):
    admin = account("admin").password_hash
    assert change(login(officer, OLD), **extra).status_code == 422
    assert account("admin").password_hash == admin
    assert verify_password(OLD, account(officer).password_hash)


def test_only_the_own_account_changes(officer):
    with SessionLocal() as db:
        others = select(User.username, User.password_hash).where(User.username != officer)
        before = db.execute(others.order_by(User.id)).all()
        assert change(login(officer, OLD)).status_code == 204
        assert db.execute(others.order_by(User.id)).all() == before


def test_passwords_are_in_no_reply_log_or_record(officer, caplog):
    caplog.set_level(logging.DEBUG)
    client, wrong, weak = login(officer, OLD), "Wrong!Secret-771", "weak-one"
    replies = [change(client, current=wrong), change(client, new=weak),
               change(client, confirm="Other!Secret-9"), change(client, new="x" * 201),
               client.post("/api/profile/password", json={"new_password": NEW}), change(client)]
    assert [r.status_code for r in replies] == [400, 422, 422, 422, 422, 204]
    with SessionLocal() as db:
        stored = str(db.execute(text("SELECT * FROM audit_logs")).all()) + str(
            db.execute(text("SELECT * FROM users")).all())
    everything = "".join(r.text + str(r.headers) for r in replies) + caplog.text + stored
    for secret in (OLD, NEW, wrong, weak, "Other!Secret-9", "x" * 201):
        assert secret not in everything
    assert account(officer).password_hash not in str([e.detail for e in entries(officer)])
