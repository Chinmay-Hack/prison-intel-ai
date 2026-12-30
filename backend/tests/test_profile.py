"""An officer's own profile: details, photo, and what must not be possible."""

import io

import av
import numpy as np
import pytest
from sqlalchemy import select, text

from app.db import SessionLocal
from app.models import AuditLog, User

DETAILS = {"full_name": "Nisha Rao", "designation": "", "email": "", "phone": ""}


def jpeg(side: int = 64) -> bytes:
    target = io.BytesIO()
    with av.open(target, "w", format="mjpeg") as out:
        stream = out.add_stream("mjpeg", rate=1)
        stream.width = stream.height = side
        stream.pix_fmt = "yuvj420p"
        frame = av.VideoFrame.from_ndarray(np.full((side, side, 3), 120, np.uint8), format="rgb24")
        for packet in [*stream.encode(frame), *stream.encode(None)]:
            out.mux(packet)
    return target.getvalue()


@pytest.fixture
def me(sign_in):
    client = sign_in("analyst")
    before = client.get("/api/profile").json()
    yield client
    client.patch("/api/profile", json={k: before[k] for k in DETAILS})
    client.delete("/api/profile/photo")


def last_entry(action: str) -> AuditLog:
    with SessionLocal() as db:
        return db.scalar(select(AuditLog).where(AuditLog.action == action)
                         .order_by(AuditLog.id.desc()))


@pytest.mark.parametrize("method, path", [
    ("GET", ""), ("PATCH", ""), ("GET", "/photo"), ("POST", "/photo"), ("DELETE", "/photo"),
])
def test_needs_sign_in(anonymous, method, path):
    assert anonymous.request(method, f"/api/profile{path}", json=DETAILS).status_code == 401


def test_every_role_can_change_its_own_details(me):
    reply = me.patch("/api/profile", json={
        "full_name": "  Nisha   R. Rao ", "designation": "Statistics", "email": "nisha@example.test",
        "phone": "+91 80 0000 0000",
    })
    assert reply.status_code == 200, reply.text
    assert reply.json()["full_name"] == "Nisha R. Rao"
    assert me.get("/api/auth/me").json()["full_name"] == "Nisha R. Rao"
    assert me.get("/api/profile").json()["phone"] == "+91 80 0000 0000"


def test_the_trail_keeps_the_old_name_but_no_contact_details(me):
    old = me.get("/api/profile").json()["full_name"]
    me.patch("/api/profile", json={**DETAILS, "full_name": "N. Rao", "phone": "080 1234567"})
    entry = last_entry("profile.changed")
    assert entry.detail == {"name": {"from": old, "to": "N. Rao"}, "changed": "phone"}
    assert entry.entity_id == "analyst"


def test_contact_details_and_photo_are_encrypted(me):
    me.patch("/api/profile", json={**DETAILS, "email": "secret@example.test", "phone": "0801234567"})
    me.post("/api/profile/photo", content=jpeg())
    with SessionLocal() as db:
        row = db.execute(text(
            "SELECT email, phone, photo FROM users WHERE username = 'analyst'")).one()
    assert all(value.startswith("enc1:") for value in row)


def test_role_and_username_cannot_be_changed_here(me):
    reply = me.patch("/api/profile", json={**DETAILS, "role": "administrator", "username": "admin",
                                           "is_active": False, "id": 1})
    assert reply.status_code == 422
    after = me.get("/api/profile").json()
    assert (after["username"], after["role"]) == ("analyst", "analyst")


@pytest.mark.parametrize("change", [
    {"full_name": "  "}, {"full_name": "x" * 121}, {"email": "nobody"}, {"phone": "call me"},
])
def test_bad_details_are_refused(me, change):
    before = me.get("/api/profile").json()
    assert me.patch("/api/profile", json={**DETAILS, **change}).status_code == 422
    assert me.get("/api/profile").json() == before


def test_an_officer_cannot_take_the_name_of_another(me):
    with SessionLocal() as db:
        other = db.scalar(select(User.full_name).where(User.username == "officer"))
    assert me.patch("/api/profile", json={**DETAILS, "full_name": other.upper()}).status_code == 409


def test_photo_is_saved_shown_and_removed(me, sign_in):
    assert me.get("/api/profile/photo").status_code == 404
    picture = jpeg()
    first = me.post("/api/profile/photo", content=picture)
    assert first.status_code == 200, first.text
    assert me.get("/api/auth/me").json()["photo_changed_at"]
    shown = me.get("/api/profile/photo")
    assert shown.content == picture and shown.headers["content-type"] == "image/jpeg"
    assert sign_in("officer").get("/api/profile/photo").status_code == 404
    assert me.delete("/api/profile/photo").json()["photo_changed_at"] is None
    assert me.get("/api/profile/photo").status_code == 404
    assert last_entry("profile.photo_removed").entity_id == "analyst"


@pytest.mark.parametrize("content, status", [
    (b"", 422), (b"<svg onload='alert(1)'/>", 422), (b"\xff\xd8\xff" + b"0" * 500, 422),
    (jpeg(1100), 422), (b"\xff\xd8\xff" + b"0" * 400_000, 413),
], ids=["empty", "svg", "broken", "too many pixels", "too large"])
def test_other_files_are_refused(me, content, status):
    assert me.post("/api/profile/photo", content=content).status_code == status
    assert me.get("/api/profile/photo").status_code == 404
