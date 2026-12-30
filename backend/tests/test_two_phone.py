"""Calls between two phones: joining, roles, the two channels, ends, and that calls stay apart.

Speech recognition is a stand-in that writes one line for every stretch of sound. The browser part
(WebRTC and the microphone) is checked separately with real browsers.
"""

import io
import time
import wave

import numpy as np
import pytest
from conftest import station
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.core import qr
from app.core.config import get_settings
from app.db import SessionLocal
from app.models import AuditLog, CallParticipant, LiveFeedSession, Recording, Side, Telephone, TranscriptSegment
from app.routers import phone as phone_router
from app.services import access_numbers, analysis, live, phone_door, speech, two_phone
from app.services.speech import SpokenLine, Transcript

RATE = 16_000


class Clock:
    def __init__(self):
        self.duration, self.now = 900.0, 0.0

    def read(self):
        return min(self.duration, self.now)

    def stop(self):
        pass


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(live, "_monitors", {})
    monkeypatch.setattr(live, "waiting", {})
    monkeypatch.setattr(two_phone, "_calls", {})
    monkeypatch.setattr(phone_router, "_wrong", {})
    monkeypatch.setattr(analysis, "_latest", None)
    monkeypatch.setattr(phone_door, "is_open", lambda: True)
    monkeypatch.setattr(phone_door, "addresses", lambda: ["192.168.1.20", "192.168.137.1"])
    monkeypatch.setattr(speech, "has_speech", lambda clip: bool(np.abs(clip).max(initial=0) > 0.01))

    def transcribe(samples, language, earlier, usual=None):
        loud = np.flatnonzero(np.abs(samples) > 0.01)
        if not loud.size:
            return Transcript(None, [], "test-model", None)
        # The loudness says who it is, so that a mix-up would be seen.
        level = round(float(np.abs(samples).max()) * 100)
        start, end = loud[0] / RATE, loud[-1] / RATE
        return Transcript("kn", [SpokenLine(round(start, 2), round(end, 2), f"tone {level}", None)],
                          "test-model", None)

    monkeypatch.setattr(speech, "transcribe_chunk", transcribe)


@pytest.fixture
def officer(sign_in):
    return sign_in("officer")


@pytest.fixture
def door():
    with TestClient(phone_router.door, base_url="https://testserver") as client:
        yield client


def tone(seconds: float, level: float, pitch=220, rate=RATE) -> bytes:
    t = np.arange(int(seconds * rate)) / rate
    return (np.sin(2 * np.pi * pitch * t) * level * 32767).astype("<i2").tobytes()


def begin(officer, code=None) -> str:
    reply = officer.post("/api/live/calls", json={"telephone_code": code or station()})
    assert reply.status_code == 201, reply.text
    return reply.json()["code"]


def tokens(client, code) -> dict[str, str]:
    """What the camera of a phone reads from the two QR codes on the officer's screen."""
    shown, found = client.get(f"/api/live/{code}/joining").json(), {}
    for side in ("prison", "visitor"):
        links = [read_qr(rows) for rows in shown[side]["qr"]]
        pages = [link.split("#")[0] for link in links]
        assert not links or pages == [f"{page}/{side}" for page in shown["pages"]]
        found[side] = links[0].split("#")[1] if links else None
    return found


def try_to_join(door, side, token, step="join"):
    return door.post(f"/call/{step}", json={"side": side, "token": token})


def enter(door, side, token) -> dict:
    reply = try_to_join(door, side, token)
    assert reply.status_code == 200, reply.text
    headers = {"X-Call-Key": reply.json()["key"]}
    assert door.post("/call/ready", headers=headers).status_code == 200
    return headers


def connect(officer, door):
    code = begin(officer)
    given = tokens(officer, code)
    a, b = enter(door, "prison", given["prison"]), enter(door, "visitor", given["visitor"])
    call = two_phone.find(code)
    call.monitor.clock = Clock()
    return call, a, b


def say(door, headers, number, start, raw, rate=RATE):
    return door.post(f"/call/sound?number={number}&start={start}&rate={rate}",
                     content=raw, headers=headers)


def finish(call):
    monitor = call.monitor
    monitor.ended_at -= two_phone.LAST_SOUND_SECONDS
    while monitor.listen():
        pass
    monitor.think(final=True)
    monitor.finish()


# --- QR codes: read back with a reader that shares no code with the writer --------------------

def read_qr(rows: list[str]) -> str:
    size = len(rows)
    version = (size - 17) // 4
    dark = [[c == "1" for c in row] for row in rows]
    spots = [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
             (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8)]
    word = int("".join("01"[dark[r][c]] for r, c in spots), 2) ^ 0b101010000010010
    rest = word
    for i in range(14, 9, -1):
        if rest >> i & 1:
            rest ^= 0b10100110111 << (i - 10)
    assert rest == 0, "format bits are damaged"
    second = ([(size - 1 - i, 8) for i in range(7)] + [(8, size - 8 + i) for i in range(8)])
    assert int("".join("01"[dark[r][c]] for r, c in second), 2) ^ 0b101010000010010 == word
    assert word >> 13 == 0, "error correction level M"
    mask = word >> 10 & 7
    masks = [lambda i, j: (i + j) % 2, lambda i, j: i % 2, lambda i, j: j % 3,
             lambda i, j: (i + j) % 3, lambda i, j: (i // 2 + j // 3) % 2,
             lambda i, j: (i * j) % 2 + (i * j) % 3, lambda i, j: ((i * j) % 2 + (i * j) % 3) % 2,
             lambda i, j: ((i + j) % 2 + (i * j) % 3) % 2]
    middle = {1: None, 2: 18, 3: 22, 4: 26, 5: 30, 6: 34}[version]

    def reserved(r, c):
        corner = (r < 9 and c < 9) or (r < 9 and c >= size - 8) or (r >= size - 8 and c < 9)
        near = middle is not None and abs(r - middle) <= 2 and abs(c - middle) <= 2
        return corner or near or r == 6 or c == 6

    bits, up, column = [], True, size - 1
    while column > 0:
        column -= column == 6
        for r in (range(size - 1, -1, -1) if up else range(size)):
            for c in (column, column - 1):
                if not reserved(r, c):
                    bits.append(dark[r][c] ^ (masks[mask](r, c) == 0))
        up, column = not up, column - 2
    words = [int("".join("01"[b] for b in bits[i:i + 8]), 2) for i in range(0, len(bits) // 8 * 8, 8)]
    blocks, data = {1: (1, 16), 2: (1, 28), 3: (1, 44), 4: (2, 32), 5: (2, 43), 6: (4, 27)}[version]
    repair = {1: 10, 2: 16, 3: 26, 4: 18, 5: 24, 6: 16}[version]

    def times(a, b):
        out = 0
        while b:
            out ^= a if b & 1 else 0
            a = a << 1 ^ (0x11D if a & 0x80 else 0)
            b >>= 1
        return out

    text = b""
    for k in range(blocks):
        block = words[k:blocks * data:blocks] + words[blocks * data + k:blocks * (data + repair):blocks]
        root = 1
        for _ in range(repair):  # a valid block is zero at every root
            total = 0
            for value in block:
                total = times(total, root) ^ value
            assert total == 0, "repair words are wrong"
            root = times(root, 2)
        text += bytes(block[:data])
    stream = "".join(f"{byte:08b}" for byte in text)
    assert stream[:4] == "0100"
    count = int(stream[4:12], 2)
    return bytes(int(stream[12 + 8 * i:20 + 8 * i], 2) for i in range(count)).decode()


@pytest.mark.parametrize("length", [1, 14, 20, 26, 40, 42, 60, 62, 74, 84, 100, 106])
def test_qr_codes_can_be_read(length):
    text = ("https://192.168.137.1:8443/#aZ09_-" * 4)[:length]
    assert read_qr(["".join("01"[d] for d in row) for row in qr.matrix(text)]) == text


def test_qr_repair_words_match_a_published_example():
    data = [32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17]
    assert qr._repair(data, 10) == [196, 35, 39, 119, 235, 215, 231, 226, 93, 23]


def test_a_qr_code_that_would_not_fit_is_refused():
    with pytest.raises(ValueError):
        qr.matrix("x" * 107)


# --- joining ----------------------------------------------------------------------------------

@pytest.mark.parametrize("first, second", [("prison", "visitor"), ("visitor", "prison")])
def test_a_call_waits_until_both_phones_are_there(officer, door, first, second):
    phone = station()
    code = begin(officer, phone)
    seen = officer.get(f"/api/live/{code}").json()
    assert (seen["state"], seen["kind"], seen["recording_code"]) == ("waiting", "two_phones", None)
    given = tokens(officer, code)
    assert given["prison"] != given["visitor"] and all(len(t) == 22 for t in given.values())
    shown = officer.get(f"/api/live/{code}/joining").json()
    assert shown["pages"] == ["https://192.168.1.20:8443", "https://192.168.137.1:8443"]
    assert shown["prison_link"] == "https://localhost:8443/prison#" + given["prison"]
    # The prisoner side sees which telephone it is. A visitor learns neither that nor the session.
    assert try_to_join(door, "prison", given["prison"], "open").json() == {
        "side": "prison", "telephone": phone}
    assert try_to_join(door, "visitor", given["visitor"], "open").json() == {
        "side": "visitor", "telephone": None}
    # Opening the page takes no place.
    assert not any(one.key_hash for one in two_phone.find(code).phones.values())
    a = enter(door, first, given[first])
    state = door.post("/call/state", headers=a, json={"link": "new", "dropped_seconds": 0}).json()
    assert state["seconds"] is None and state["other"] == "waiting"
    assert officer.get(f"/api/live/{code}").json()["state"] == "waiting"
    enter(door, second, given[second])
    seen = officer.get(f"/api/live/{code}").json()
    # Both are in one session, on one telephone, with one recording.
    assert seen["state"] == "running" and seen["recording_code"] and seen["telephone"]["code"] == phone
    assert [(p["side"], p["state"]) for p in seen["phones"]] == [
        ("prison", "connected"), ("visitor", "connected")]


@pytest.mark.parametrize("side", ["prison", "visitor"])
def test_only_one_phone_fits_on_each_side(officer, door, side):
    code = begin(officer)
    given = tokens(officer, code)
    first = enter(door, side, given[side])
    for step in ("open", "join"):
        third = try_to_join(door, side, given[side], step)
        assert (third.status_code, third.json()) == (404, {"detail": two_phone.NO_QR})
    shown = officer.get(f"/api/live/{code}/joining").json()
    assert shown[side]["qr"] == [] and tokens(officer, code)[side] is None
    assert (shown["prison_link"] is None) == (side == "prison")
    assert door.post("/call/ready", headers=first).status_code == 200  # still in
    # Only the officer can give the place to another phone, with a new QR code.
    assert officer.post(f"/api/live/{code}/joining/{side}").status_code == 200
    assert door.post("/call/ready", headers=first).status_code == 401
    fresh = tokens(officer, code)[side]
    assert fresh != given[side] and try_to_join(door, side, given[side]).status_code == 404
    enter(door, side, fresh)


def test_two_phones_that_tap_at_once_do_not_share_a_place(officer, door):
    from concurrent.futures import ThreadPoolExecutor

    token = tokens(officer, begin(officer))["visitor"]
    with ThreadPoolExecutor(6) as pool:
        replies = list(pool.map(lambda _: try_to_join(door, "visitor", token).status_code, range(6)))
    assert sorted(replies) == [200, 404, 404, 404, 404, 404]


def test_a_token_fits_one_side_of_one_call(officer, door):
    first, second = begin(officer), begin(officer)
    one, two = tokens(officer, first), tokens(officer, second)
    assert len({*one.values(), *two.values()}) == 4
    for step in ("open", "join"):
        for given in (one, two):
            assert try_to_join(door, "visitor", given["prison"], step).status_code == 404
            assert try_to_join(door, "prison", given["visitor"], step).status_code == 404
    assert not any(phone.key_hash for call in two_phone._calls.values() for phone in call.phones.values())
    enter(door, "visitor", two["visitor"])
    assert two_phone.find(second).phones[Side.VISITOR].key_hash
    assert two_phone.find(first).phones[Side.VISITOR].key_hash is None
    assert tokens(officer, first) == one  # the other call did not notice


def test_the_time_to_join_runs_out_and_an_unused_call_ends(officer, door):
    code = begin(officer)
    given = tokens(officer, code)
    call = two_phone.find(code)
    for one in call.phones.values():
        one.expires = time.monotonic() - 1
    for side in ("prison", "visitor"):
        for step in ("open", "join"):
            assert try_to_join(door, side, given[side], step).json() == {"detail": two_phone.NO_QR}
    assert tokens(officer, code) == {"prison": None, "visitor": None}
    call.tick()
    seen = officer.get(f"/api/live/{code}").json()
    assert (seen["state"], seen["end_reason"], seen["recording_code"]) == ("ended", "not_joined", None)


@pytest.mark.parametrize("joined", [(), ("visitor",), ("prison",), ("prison", "visitor")])
def test_after_the_end_neither_side_can_come_back(officer, door, joined):
    phone = station()
    code = begin(officer, phone)
    given = tokens(officer, code)
    keys = [enter(door, side, given[side]) for side in joined]
    old = two_phone.find(code)
    assert officer.post(f"/api/live/{code}/stop").status_code == 200
    assert not any(one.token for one in old.phones.values())
    for headers in keys:  # whoever was there is sent away
        assert door.get("/call/events?after=0", headers=headers).json()["events"][-1]["type"] == "ended"
        assert door.post("/call/ready", headers=headers).status_code == 410
    again = begin(officer, phone) if len(joined) < 2 else None  # the next call on this telephone
    for side in ("prison", "visitor"):
        for step in ("open", "join"):
            assert try_to_join(door, side, given[side], step).status_code == 404
        assert officer.post(f"/api/live/{code}/joining/{side}").status_code == 409
    assert officer.get(f"/api/live/{code}/joining").status_code == 409
    if again:
        assert not set(tokens(officer, again).values()) & set(given.values())
    else:
        finish(old)
        assert officer.get(f"/api/live/{code}").json()["recording_code"]  # kept
    with SessionLocal() as db:
        steps = db.scalars(select(AuditLog.action).where(AuditLog.entity_id == code)).all()
    assert {"live.started", "live.stopped", "live.ended"} <= set(steps)
    assert steps.count("live.phone_joined") == len(joined)


def test_tokens_are_random_and_never_written_down(officer, door, sign_in, caplog):
    phone = station()
    code = begin(officer, phone)
    given = tokens(officer, code)
    number = number_of(officer, phone)
    links = officer.get(f"/api/live/{code}/joining").json()
    assert number not in str(links) and not any(number in t or code in t for t in given.values())
    visible = [door.get("/visitor").text, door.get("/phone.js").text,
               officer.get(f"/api/live/{code}").text, officer.get("/api/live").text,
               officer.get("/api/telephones").text,
               sign_in("analyst").get(f"/api/live/{code}/joining").text]
    try_to_join(door, "visitor", given["prison"])
    visible.append(try_to_join(door, "visitor", given["visitor"], "open").text)
    headers = enter(door, "visitor", given["visitor"])
    visible.append(door.post("/call/state", headers=headers,
                             json={"link": "new", "dropped_seconds": 0}).text)
    with SessionLocal() as db:
        rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(8)).all()
        visible += [f"{r.entity_id} {r.detail}" for r in rows]
        assert ("live.join_refused", {"side": "visitor"}) in [(r.action, r.detail) for r in rows]
    visible.append(caplog.text)
    assert not any(token in text for text in visible for token in given.values())


def test_guessing_tokens_is_slowed_down(officer, door):
    token = tokens(officer, begin(officer))["visitor"]
    for odd in ("", "short", "x" * 23, "<script>" + "x" * 14):
        reply = try_to_join(door, "visitor", odd)
        assert reply.status_code == 422 and (not odd or odd not in reply.text)
    assert try_to_join(door, "speaker_1", token).status_code == 422
    for _ in range(phone_router.TRIES):
        assert try_to_join(door, "visitor", "x" * 22).status_code == 404
    assert try_to_join(door, "visitor", token).status_code == 429
    phone_router._wrong.clear()  # a minute later
    enter(door, "visitor", token)


# --- the permanent number of a telephone --------------------------------------------------------

def number_of(client, phone) -> str:
    items = client.get("/api/telephones").json()["items"]
    return next(item["access_number"] for item in items if item["code"] == phone)


def test_every_telephone_gets_its_own_number_and_keeps_it(sign_in):
    admin = sign_in("admin")
    entry = {"prison": "Test prison", "block": "B", "name": "New", "station_number": "1", "is_demo": True}
    made = admin.post("/api/telephones/bulk", json={"telephones": [entry] * 5}).json()
    found = [item["access_number"] for item in made]
    assert all(len(n) == 6 and n.isdigit() for n in found) and len(set(found)) == 5
    everything = [i["access_number"] for i in admin.get("/api/telephones").json()["items"]]
    assert len(set(everything)) == len(everything) and None not in everything
    admin.patch(f"/api/telephones/{made[0]['code']}", json={"name": "Other name"})
    assert number_of(admin, made[0]["code"]) == found[0]


def test_a_number_that_is_taken_is_not_given_again(monkeypatch):
    phone = station()
    with SessionLocal() as db:
        taken = db.scalar(select(Telephone).where(Telephone.code == phone)).access_number
    drawn = iter([taken, taken, "999999"])
    monkeypatch.setattr(access_numbers, "new_number", lambda: next(drawn))
    other = station()
    with SessionLocal() as db:
        assert db.scalar(select(Telephone).where(Telephone.code == other)).access_number == "999999"


def test_numbers_are_encrypted_and_shown_to_few(sign_in):
    phone = station()
    number = number_of(sign_in("officer"), phone)
    assert number_of(sign_in("admin"), phone) == number
    for name in ("superintendent", "analyst"):
        client = sign_in(name)
        assert number_of(client, phone) is None
        assert number not in client.get(f"/api/telephones/{phone}").text
    with SessionLocal() as db:
        raw = db.execute(text("SELECT access_number, access_digest FROM telephones WHERE code = :c"),
                         {"c": phone}).one()
    assert raw[0].startswith("enc1:") and number not in raw[0] and number not in raw[1]


def test_a_number_does_not_open_a_call_any_more(officer, door):
    phone = station()
    number = number_of(officer, phone)
    begin(officer, phone)
    for body in ({"side": "visitor", "number": number}, {"side": "visitor", "token": number}):
        assert door.post("/call/join", json=body).status_code == 422
    assert door.post("/call/look", json={"side": "visitor", "number": number}).status_code in (404, 405)


def test_a_new_number_replaces_the_old_one_and_leaves_calls_alone(sign_in):
    officer, admin = sign_in("officer"), sign_in("admin")
    phone = station()
    old = number_of(officer, phone)
    code = begin(officer, phone)
    given = tokens(officer, code)
    for name in ("officer", "superintendent", "analyst"):
        assert sign_in(name).post(f"/api/telephones/{phone}/access-number").status_code == 403
    new = admin.post(f"/api/telephones/{phone}/access-number").json()["access_number"]
    assert new != old and number_of(officer, phone) == new and tokens(officer, code) == given
    with SessionLocal() as db:
        row = db.scalar(select(AuditLog).where(
            AuditLog.action == "telephone.access_number_renewed", AuditLog.entity_id == phone))
        assert row and old not in str(row.detail) and new not in str(row.detail)


def test_guessing_keys_is_slowed_down(door):
    for _ in range(phone_router.TRIES):
        assert door.post("/call/ready", headers={"X-Call-Key": "x"}).status_code == 401
    assert door.post("/call/ready", headers={"X-Call-Key": "x"}).status_code == 429


def test_the_door_leads_nowhere_else(door):
    assert {door.get(p).status_code for p in ("/", "/prison", "/visitor")} == {200}
    for path in ("/api/live", "/api/auth/me", "/docs", "/openapi.json", "/index.html", "/..%2fmain.py"):
        assert door.get(path).status_code == 404, path
    page = door.get("/")
    assert "default-src 'none'" in page.headers["content-security-policy"]
    assert page.headers["cache-control"] == "no-store"
    foreign = door.post("/call/open", json={"side": "visitor", "token": "x" * 22}, headers={"Origin": "https://evil.example"})
    assert foreign.status_code == 403
    assert door.post("/call/sound?number=1&start=0&rate=16000").status_code == 401
    big = b"0" * (phone_router.MAX_PIECES_BYTES + 1)
    assert door.post("/call/sound?number=1&start=0&rate=16000", content=big).status_code == 413


def test_only_the_officer_in_control_gets_the_qr_codes(officer, sign_in):
    code = begin(officer)
    assert sign_in("analyst").get(f"/api/live/{code}/joining").status_code == 403
    assert sign_in("superintendent").get(f"/api/live/{code}/joining").status_code == 200
    with TestClient(officer.app) as stranger:
        assert stranger.get(f"/api/live/{code}/joining").status_code == 401
    with SessionLocal() as db:
        from app.models import User
        row = db.scalar(select(LiveFeedSession).where(LiveFeedSession.code == code))
        other = db.scalar(select(User).where(User.username == "superintendent"))
        row.started_by_id = other.id
        db.commit()
    for reply in (officer.get(f"/api/live/{code}/joining"), officer.post(f"/api/live/{code}/joining/prison"),
                  officer.post(f"/api/live/{code}/stop")):
        assert reply.status_code == 403


def test_one_call_for_each_station_and_waiting_calls_count(officer):
    code = station()
    begin(officer, code)
    assert officer.post("/api/live/calls", json={"telephone_code": code}).status_code == 409
    for _ in range(get_settings().max_live_sessions - 1):
        begin(officer)
    refused = officer.post("/api/live/calls", json={"telephone_code": station()})
    assert refused.status_code == 409 and "in progress" in refused.json()["detail"]


def test_a_station_without_authorization_or_a_closed_door_is_refused(officer, monkeypatch):
    phone = station(monitoring_authorized=False)
    assert officer.post("/api/live/calls", json={"telephone_code": phone}).status_code in (403, 409)
    monkeypatch.setattr(phone_door, "is_open", lambda: False)
    reply = officer.post("/api/live/calls", json={"telephone_code": station()})
    assert reply.status_code == 409 and "cannot join" in reply.json()["detail"]


# --- the two channels -------------------------------------------------------------------------

def test_the_side_comes_from_how_the_phone_joined_and_is_stored(officer, door):
    call, a, b = connect(officer, door)
    call.monitor.clock.now = 5
    say(door, a, 1, 0.0, tone(2, 0.5))
    say(door, a, 2, 2.0, bytes(2 * RATE * 3))
    say(door, b, 1, 0.0, bytes(2 * RATE * 3))
    say(door, b, 2, 3.0, tone(1.5, 0.2, 330) + bytes(RATE))
    call.monitor.clock.now = 5.2
    assert officer.post(f"/api/live/{call.code}/stop").status_code == 200
    finish(call)
    seen = officer.get(f"/api/live/{call.code}").json()
    assert (seen["state"], seen["end_reason"]) == ("ended", "officer_ended")
    with SessionLocal() as db:
        recording = db.scalar(select(Recording).where(Recording.code == seen["recording_code"]))
        lines = db.scalars(select(TranscriptSegment).where(
            TranscriptSegment.recording_id == recording.id).order_by(TranscriptSegment.position)).all()
        assert [(line.speaker, line.text) for line in lines] == [("prison", "tone 50"), ("visitor", "tone 20")]
        assert recording.source.value == "authorized_live"
        sealed = (get_settings().audio_dir / recording.storage_name).read_bytes()
        assert b"RIFF" not in sealed[:64]
    audio = officer.get(f"/api/recordings/{seen['recording_code']}/audio")
    with wave.open(io.BytesIO(audio.content)) as file:
        sound = np.frombuffer(file.readframes(file.getnframes()), "<i2").reshape(-1, 2) / 32768
    assert np.abs(sound[:RATE, 0]).max() > 0.45 and np.abs(sound[:RATE, 1]).max() < 0.01
    assert not two_phone._parts_folder(call.code).exists()


def test_repeated_early_and_missing_sound(officer, door):
    call, a, _ = connect(officer, door)
    track = call.phones[Side.PRISON].track
    call.monitor.clock.now = 10
    say(door, a, 1, -0.5, tone(1, 0.5))  # half of it was before the call
    assert track.end == RATE // 2
    say(door, a, 1, -0.5, tone(1, 0.5))  # the phone did not hear that it had arrived
    assert track.end == RATE // 2
    say(door, a, 2, 0.6, tone(1, 0.5))  # an inaccurate clock is not a gap
    assert track.end == 3 * RATE // 2 and track.missing == 0
    say(door, a, 3, 4.5, tone(1, 0.5))  # three seconds never came
    assert track.missing == 3 * RATE
    assert np.abs(track.samples[2 * RATE:4 * RATE]).max() == 0
    seen = officer.get(f"/api/live/{call.code}").json()["phones"][0]
    assert seen["missing_seconds"] == 3.0
    assert say(door, a, 4, "nan", tone(1, 0.5)).status_code == 422
    assert say(door, a, 4, 5, b"odd").status_code == 422


def test_other_sampling_rates_are_converted(officer, door):
    call, a, _ = connect(officer, door)
    call.monitor.clock.now = 10
    for number in range(8):
        say(door, a, number, number * 0.25, tone(0.25, 0.5, rate=48_000), rate=48_000)
    assert abs(call.phones[Side.PRISON].track.end - 2 * RATE) < RATE * 0.05


def test_two_calls_never_mix(officer, door):
    one, a1, b1 = connect(officer, door)
    two, a2, b2 = connect(officer, door)
    for call, a, b, level in ((one, a1, b1, 0.5), (two, a2, b2, 0.3)):
        call.monitor.clock.now = 3
        say(door, a, 1, 0, tone(2, level))
        say(door, b, 1, 0, bytes(2 * RATE * 3))
    door.post("/call/signal", headers=a1, json={"type": "offer", "round": one.round, "data": {"sdp": "one"}})
    assert any(m["data"] == {"sdp": "one"} for m in one.phones[Side.VISITOR].mail)
    assert not any(m["type"] == "offer" for p in (*two.phones.values(), one.phones[Side.PRISON]) for m in p.mail)
    for call in (one, two):
        call.end("hung_up")
        finish(call)
    assert [line.text for line in one.monitor.lines] == ["tone 50"]
    assert [line.text for line in two.monitor.lines] == ["tone 30"]


def test_one_voice_in_both_phones_is_not_guessed(officer, door):
    call, a, b = connect(officer, door)
    rng = np.random.default_rng(1)
    words = np.repeat(rng.uniform(0.05, 1, 40), RATE // 10)[:4 * RATE]
    voice = np.sin(np.arange(words.size) * 0.2) * words
    call.monitor.clock.now = 6
    for headers, level in ((a, 0.5), (b, 0.45)):
        say(door, headers, 1, 0, (voice * level * 32767).astype("<i2").tobytes())
    call.end("hung_up")
    finish(call)
    assert [line.speaker for line in call.monitor.lines] == ["unknown"]
    assert two_phone.BOTH_HEARD in call.monitor.notice


# --- interruptions and ends -------------------------------------------------------------------

def test_a_lost_phone_can_come_back_and_a_gone_one_ends_the_call(officer, door):
    call, a, b = connect(officer, door)
    phone = call.phones[Side.VISITOR]
    phone.seen -= two_phone.ABSENT_SECONDS + 1
    call.tick()
    assert phone.state() == "reconnecting" and phone.interruptions == 1
    before = call.round
    assert door.post("/call/ready", headers=b).status_code == 200
    call.tick()
    assert phone.state() == "connected" and call.round == before + 1
    phone.seen = phone.expires = time.monotonic() - two_phone.GIVE_UP_SECONDS - 1000
    call.phones[Side.PRISON].seen = time.monotonic()
    call.tick()
    assert call.over == "lost"


def test_hanging_up_tells_the_other_phone(officer, door):
    call, a, b = connect(officer, door)
    assert door.post("/call/leave", headers=a).status_code == 200
    events = door.get("/call/events?after=0", headers=b).json()["events"]
    assert events[-1]["type"] == "ended" and events[-1]["data"] == {"reason": "hung_up"}


def test_a_call_cannot_be_paused_but_cancelled(officer):
    code = begin(officer)
    assert officer.post(f"/api/live/{code}/pause").status_code == 409
    assert officer.post(f"/api/live/{code}/stop").json()["end_reason"] == "cancelled"


def test_listening_is_logged_once(officer, door, sign_in):
    call, a, b = connect(officer, door)
    call.monitor.clock.now = 3
    say(door, a, 1, 0, tone(2, 0.5))
    say(door, b, 1, 0, tone(2, 0.2))
    for start in (0, 1):
        reply = officer.get(f"/api/live/{call.code}/sound?start={start}&seconds=1")
        with wave.open(io.BytesIO(reply.content)) as file:
            assert file.getnframes() == RATE
    assert sign_in("analyst").get(f"/api/live/{call.code}/sound?start=0").status_code == 403
    with SessionLocal() as db:
        steps = db.scalars(select(AuditLog.action).where(AuditLog.entity_id == call.code)).all()
    assert steps.count("live.listened") == 1
    assert {"live.started", "live.phone_joined", "live.connected"} <= set(steps)


def test_after_a_crash_the_recording_is_put_together(officer, door, monkeypatch):
    call, a, b = connect(officer, door)
    call.monitor.clock.now = 13
    say(door, a, 1, 0, tone(12, 0.5))
    say(door, b, 1, 0, tone(12, 0.2))
    call.save_parts()
    code = officer.get(f"/api/live/{call.code}").json()["recording_code"]
    folder = two_phone._parts_folder(call.code)
    assert folder.is_dir() and not any(b"RIFF" in p.read_bytes()[:64] for p in folder.iterdir())
    two_phone._calls.clear()
    monkeypatch.setattr(get_settings(), "run_worker", True)
    two_phone.recover()
    monkeypatch.setattr(get_settings(), "run_worker", False)
    assert not folder.exists()
    with SessionLocal() as db:
        recording = db.scalar(select(Recording).where(Recording.code == code))
        assert recording.storage_name and abs(recording.duration_seconds - 12) < 0.1
        assert db.scalar(select(CallParticipant).join(LiveFeedSession).where(
            LiveFeedSession.code == call.code)).joined_at


def test_doubtful_speech_follows_the_usual_language(monkeypatch):
    class Model:
        shares = iter([[("en", 0.03), ("ta", 0.9)], [("hi", 0.48), ("en", 0.2)], [("en", 0.99)]])

        def detect_language(self, _):
            return None, None, next(self.shares)

    import faster_whisper.vad
    parts = [{"start": 0, "end": RATE}, ]
    monkeypatch.setattr(faster_whisper.vad, "get_speech_timestamps", lambda *_: parts)
    found = [speech._stretches(Model(), np.zeros(RATE, np.float32), "kn")[0][2] for _ in range(3)]
    assert found == ["kn", "kn", "en"]


def test_the_certificate_is_kept_and_its_key_is_locked(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "tls_dir", tmp_path / "tls")
    first = phone_door.certificate()
    kept = [open(path, "rb").read() for path in first]
    assert b"ENCRYPTED" in kept[1]
    phone_door.certificate()
    assert [open(path, "rb").read() for path in first] == kept
    monkeypatch.setattr(phone_door, "addresses", lambda: ["10.0.0.7"])
    phone_door.certificate()
    assert open(first[0], "rb").read() != kept[0]
