"""The local command that sets a new administrator password."""

import getpass
import itertools
import logging
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, make_url, select, text
from sqlalchemy.exc import OperationalError

from app import reset_password
from app.core.security import hash_password, verify_password
from app.db import SessionLocal, utcnow
from app.main import app
from app.models import AuditLog, Role, User

OLD, NEW = "old-Test-secret-1", "River!Lantern-482"
_numbers = itertools.count(1)


def account(username) -> User:
    with SessionLocal() as db:
        return db.scalar(select(User).where(User.username == username))


def add(role="administrator", **changes) -> str:
    name = f"chief{next(_numbers)}"
    with SessionLocal() as db:
        db.add(User(**{"username": name, "full_name": "Lakshmi Testcase", "is_demo": True,
                       "role_id": db.scalar(select(Role.id).where(Role.name == role)),
                       "password_hash": hash_password(OLD), **changes}))
        db.commit()
    return name


def login(username, password) -> TestClient:
    client = TestClient(app)
    client.reply = client.post("/api/auth/login", json={"username": username, "password": password})
    return client


def last_entry() -> AuditLog:
    with SessionLocal() as db:
        return db.scalar(select(AuditLog).where(AuditLog.action == "profile.password_reset")
                         .order_by(AuditLog.id.desc()))


def entry_count() -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(AuditLog))


@pytest.fixture
def run(monkeypatch):
    """Answers the questions of the command. Fails on a question nobody expected."""
    monkeypatch.setattr(reset_password, "_has_window", lambda: True)

    def _run(username, typed=None, hidden=()):
        answers = iter(hidden)
        monkeypatch.setattr("builtins.input", lambda _: username if typed is None else typed)
        monkeypatch.setattr(getpass, "getpass", lambda _: next(answers))
        code = reset_password.main(["--username", username])
        assert next(answers, None) is None, "not every answer was used"
        return code

    return _run


def test_reset_works_and_ends_every_session(run, sign_in):
    name = add(failed_logins=2)
    first, second, other = login(name, OLD), login(name, OLD), sign_in("admin")
    with SessionLocal() as db:
        db.scalar(select(User).where(User.username == name)).locked_until = \
            utcnow().replace(year=2099)
        db.commit()
    before = account(name)
    assert run(name, hidden=[NEW, NEW]) == 0
    after = account(name)
    assert after.password_hash.startswith("$argon2") and verify_password(NEW, after.password_hash)
    assert (after.role_id, after.is_active, after.full_name) == (
        before.role_id, before.is_active, before.full_name)
    assert [c.get("/api/auth/me").status_code for c in (first, second, other)] == [401, 401, 200]
    assert login(name, OLD).reply.status_code == 401
    assert login(name, NEW).reply.status_code == 200
    entry = last_entry()
    assert entry.success and entry.entity_id == name and entry.user_id is None
    assert entry.detail["sessions_ended"] == 2 and entry.detail["method"] == "local command"


def test_no_other_account_changes(run):
    name = add()
    with SessionLocal() as db:
        others = select(User.username, User.password_hash).where(User.username != name)
        before = db.execute(others.order_by(User.id)).all()
        assert run(name, hidden=[NEW, NEW]) == 0
        assert db.execute(others.order_by(User.id)).all() == before


def test_unknown_account(run, capsys):
    assert run("Secret-typed-here") == 1
    assert "no account" in capsys.readouterr().out
    entry = last_entry()
    assert not entry.success and entry.detail["reason"] == "unknown_account"
    assert entry.entity_id is None and "Secret-typed-here" not in str(entry.detail)


@pytest.mark.parametrize("role", ["superintendent", "officer", "analyst"])
def test_only_administrators(run, role):
    name = add(role)
    assert run(name) == 1
    assert verify_password(OLD, account(name).password_hash)
    assert last_entry().detail["reason"] == "not_an_administrator"


def test_a_switched_off_account_stays_off(run):
    name = add(is_active=False)
    assert run(name) == 1
    assert not account(name).is_active and verify_password(OLD, account(name).password_hash)


@pytest.mark.parametrize("typed", ["", "y", "yes", "admin"])
def test_the_username_must_be_typed_again(run, typed):
    name = add()
    client = login(name, OLD)
    assert run(name, typed=typed) == 1
    assert client.get("/api/auth/me").status_code == 200
    assert verify_password(OLD, account(name).password_hash)
    assert last_entry().detail["reason"] == "not_confirmed"


def test_weak_passwords_are_refused_with_the_same_rules(run, capsys):
    name = add()
    client = login(name, OLD)
    assert run(name, hidden=["Short!1a", f"River!{name.upper()}-48x", OLD]) == 1
    shown = capsys.readouterr().out
    assert "12 characters" in shown and "name or username" in shown and "different" in shown
    assert verify_password(OLD, account(name).password_hash)
    assert client.get("/api/auth/me").status_code == 200
    assert last_entry().detail["reason"] == "no_suitable_password"


def test_a_typing_mistake_can_be_corrected(run):
    name = add()
    assert run(name, hidden=[NEW, NEW + "x", NEW, NEW]) == 0
    assert verify_password(NEW, account(name).password_hash)


def test_stopping_changes_nothing(run, monkeypatch, capsys):
    name = add()

    def stop(_):
        raise KeyboardInterrupt

    monkeypatch.setattr(reset_password, "_ask_hidden", stop)
    assert run(name) == 1
    assert "Nothing changed" in capsys.readouterr().out
    assert verify_password(OLD, account(name).password_hash)


def test_an_account_demoted_meanwhile_is_not_reset(run, monkeypatch):
    name = add()

    def demote(user):
        with SessionLocal() as db:
            db.scalar(select(User).where(User.username == name)).role_id = db.scalar(
                select(Role.id).where(Role.name == "officer"))
            db.commit()
        return NEW

    monkeypatch.setattr(reset_password, "_ask_password", demote)
    assert run(name) == 1
    assert verify_password(OLD, account(name).password_hash)


def test_passwords_are_never_shown_logged_or_recorded(run, capsys, caplog):
    caplog.set_level(logging.DEBUG)
    name, weak = add(), "weak-One-typed"
    assert run(name, hidden=[weak, NEW, NEW]) == 0
    with SessionLocal() as db:
        stored = str(db.execute(text("SELECT * FROM audit_logs")).all()) + str(
            db.execute(text("SELECT * FROM users")).all())
    out = capsys.readouterr()
    everything = out.out + out.err + caplog.text + stored
    for secret in (OLD, NEW, weak):
        assert secret not in everything
    assert account(name).password_hash not in out.out + out.err + caplog.text


def test_database_errors_do_not_show_stored_values(run, monkeypatch, capsys):
    def broken(*_):
        raise OperationalError("UPDATE users", {"password_hash": "$argon2-secret"}, Exception())

    monkeypatch.setattr(reset_password.passwords, "replace", broken)
    name = add()
    assert run(name, hidden=[NEW, NEW]) == 1
    out = capsys.readouterr()
    assert "Nothing changed" in out.out and "argon2" not in out.out + out.err
    assert verify_password(OLD, account(name).password_hash)


def test_a_refusal_that_cannot_be_recorded_shows_no_details(run, monkeypatch, capsys):
    def broken(*_, **__):
        raise OperationalError("INSERT INTO audit_logs", {"x": "stored-value"}, Exception())

    monkeypatch.setattr(reset_password, "_record", broken)
    assert run(add("officer")) == 1
    out = capsys.readouterr()
    assert "Nothing changed" in out.out and "stored-value" not in out.out + out.err


def test_the_account_must_be_named_and_a_password_cannot_be_passed(capsys):
    for arguments in ([], ["admin"], ["--username", "admin", "--password", NEW]):
        with pytest.raises(SystemExit):
            reset_password.main(arguments)


def test_needs_a_real_window(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", type("Pipe", (), {"isatty": lambda self: False})())
    before = entry_count()
    assert reset_password.main(["--username", "admin"]) == 1
    assert "PowerShell" in capsys.readouterr().out and entry_count() == before


@pytest.mark.parametrize("url, local", [
    ("sqlite:///x.db", True), ("postgresql+psycopg://a@127.0.0.1:5433/x", True),
    ("postgresql://a@localhost/x", True), ("postgresql://a@10.0.0.5/x", False),
    ("postgresql://a@/x?host=db.example.org", False), ("postgresql://a@/x", False),
    ("postgresql://a@localhost/x?host=db.example.org", False),
])
def test_only_a_database_on_this_computer(url, local):
    assert reset_password.is_local(make_url(url)) is local


def test_no_web_address_leads_to_it(anonymous):
    paths = anonymous.get("/api/openapi.json").json()["paths"]
    assert [p for p in paths if "password" in p or "reset" in p] == [
        "/api/profile/password", "/api/users/{user_id}/password"]
