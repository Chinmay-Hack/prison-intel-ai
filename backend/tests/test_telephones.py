"""Telephone stations, several calls at once, reports, encryption and retention."""

import threading
import time
from datetime import timedelta

import pytest
from conftest import station
from sqlalchemy import select, text
from test_live import (  # noqa: F401  (quiet is a fixture)
    SCRIPT, StillClock, advance, hear, play_through, quiet, ramp, session, timed,
)
from test_recordings import upload

from app.core import crypto
from app.core.config import get_settings
from app.db import SessionLocal, engine, utcnow
from app.models import Alert, AuditLog, Recording, RecordingStatus, Telephone, TranscriptSegment
from app.services import gpu, live, retention, speech
from app.services.speech import SpokenLine, Transcript


def entry(code, **changes):
    return {
        "code": code, "name": f"Phone {code}", "prison": "Fictional Prison", "block": "Block X",
        "station_number": "1", "location": "Corridor", "is_demo": True, **changes,
    }


READY = {"feed_connected": True, "monitoring_authorized": True, "authorization_reference": "DEMO"}


# --- The register -----------------------------------------------------------------------

def test_register_one_and_find_it(sign_in):
    client = sign_in("admin")
    reply = client.post("/api/telephones", json=entry("one-001", **READY))
    assert reply.status_code == 201, reply.text
    phone = reply.json()
    assert phone["code"] == "ONE-001" and phone["status"] == "idle" and phone["call"] is None
    for query in ({"q": "one-001"}, {"block": "Block X"}, {"prison": "Fictional Prison"},
                  {"status": "idle"}):
        assert "ONE-001" in [p["code"] for p in client.get("/api/telephones", params=query).json()["items"]]
    assert sign_in("officer").get("/api/telephones/one-001").json()["calls"] == []
    assert {"prison": "Fictional Prison", "block": "Block X"} in client.get("/api/telephones").json()["areas"]


def test_a_station_id_can_only_be_used_once(sign_in):
    client = sign_in("admin")
    assert client.post("/api/telephones", json=entry("DUP-1")).status_code == 201
    again = client.post("/api/telephones", json=entry("dup-1", name="Another"))
    assert again.status_code == 409 and "DUP-1" in again.json()["detail"]


def test_bulk_registration_is_all_or_nothing(sign_in):
    client = sign_in("admin")
    before = client.get("/api/telephones").json()["counts"]["total"]
    many = {"telephones": [entry(f"BULK-{n:03d}") for n in range(1, 31)]}
    assert len(client.post("/api/telephones/bulk", json=many).json()) == 30
    clash = {"telephones": [entry("BULK-031"), entry("BULK-030")]}
    assert client.post("/api/telephones/bulk", json=clash).status_code == 409
    twice = {"telephones": [entry("BULK-040"), entry("bulk-040")]}
    assert client.post("/api/telephones/bulk", json=twice).status_code == 409
    assert client.get("/api/telephones").json()["counts"]["total"] == before + 30


@pytest.mark.parametrize("wrong", [
    {"code": "a b"}, {"code": ""}, {"block": " "}, {"monitoring_authorized": True},
])
def test_bad_details_are_refused(sign_in, wrong):
    body = entry("BAD-1") | wrong
    assert sign_in("admin").post("/api/telephones", json=body).status_code == 422


def test_edit_and_deactivate(sign_in):
    client = sign_in("admin")
    client.post("/api/telephones", json=entry("EDIT-1", **READY))
    changed = client.patch("/api/telephones/EDIT-1", json={"name": "Library", "block": "Block Y"})
    assert changed.json()["name"] == "Library" and changed.json()["block"] == "Block Y"
    assert client.patch("/api/telephones/EDIT-1", json={"code": "OTHER"}).status_code == 422
    assert client.patch("/api/telephones/EDIT-1", json={"name": "Library"}).status_code == 409
    assert client.post("/api/telephones/EDIT-1/deactivate").json()["status"] == "inactive"
    assert client.post("/api/telephones/EDIT-1/deactivate").status_code == 409
    start = {"telephone_code": "EDIT-1", "scenario": "A"}
    assert sign_in("officer").post("/api/live", json=start).status_code == 409
    assert client.post("/api/telephones/EDIT-1/activate").json()["status"] == "idle"
    with SessionLocal() as db:
        actions = db.scalars(select(AuditLog.action).where(AuditLog.entity_id == "EDIT-1")
                             .order_by(AuditLog.id)).all()
    assert actions == ["telephone.registered", "telephone.updated", "telephone.deactivated",
                       "telephone.activated"]


def test_who_may_do_what(sign_in, anonymous):
    code = station()
    officer, analyst = sign_in("officer"), sign_in("analyst")
    for client in (officer, analyst, sign_in("superintendent")):
        assert client.get("/api/telephones").status_code == 200
        assert client.post("/api/telephones", json=entry("NO-1")).status_code == 403
        assert client.post("/api/telephones/bulk", json={"telephones": [entry("NO-1")]}).status_code == 403
        assert client.patch(f"/api/telephones/{code}", json={"name": "x"}).status_code == 403
        assert client.post(f"/api/telephones/{code}/deactivate").status_code == 403
        assert client.get("/api/settings").status_code == 403
        assert client.post("/api/settings/retention/run").status_code == 403
    assert officer.post(f"/api/telephones/{code}/feed", json={"connected": False}).status_code == 200
    assert analyst.post(f"/api/telephones/{code}/feed", json={"connected": True}).status_code == 403
    assert sign_in("admin").get(f"/api/telephones/{code}").status_code == 403  # it lists calls
    for path in ("/api/telephones", "/api/reports", "/api/reports/telephones.csv", "/api/settings"):
        assert anonymous.get(path).status_code == 401


# --- Calls ------------------------------------------------------------------------------

@pytest.mark.parametrize("state, reason", [
    ({"is_active": False}, "inactive"), ({"feed_connected": False}, "disconnected"),
    ({"monitoring_authorized": False}, "not authorized"),
])
def test_only_a_ready_station_takes_a_call(sign_in, state, reason):
    reply = sign_in("officer").post(
        "/api/live", json={"telephone_code": station(**state), "scenario": "A"})
    assert reply.status_code == 409 and reason in reply.json()["detail"]


def test_one_call_per_station(sign_in):
    client, admin, code = sign_in("officer"), sign_in("admin"), station()
    body = {"telephone_code": code, "scenario": "A"}
    assert client.post("/api/live", json=body).status_code == 201
    assert "already has a call" in client.post("/api/live", json=body).json()["detail"]
    assert admin.post(f"/api/telephones/{code}/deactivate").status_code == 409
    assert admin.patch(f"/api/telephones/{code}", json={"monitoring_authorized": False}).status_code == 409
    assert client.post("/api/live", json={"telephone_code": "NOPE", "scenario": "A"}).status_code == 404


def place(client, monkeypatch, scripts):
    """One call for each script, each on its own telephone. Audio decides what is heard."""
    monitors, spoken = {}, {}
    for key, texts in scripts.items():
        script = timed(texts)
        duration = script[-1][1] + 1
        source = upload(client, ramp(duration)).json()["code"]
        code = station(block=f"Block {key}")
        reply = client.post("/api/live", json={"telephone_code": code, "recording_code": source})
        assert reply.status_code == 201, reply.text
        monitor = live.find(reply.json()["code"])
        monitor.clock = StillClock(monitor.clock.duration)
        monitors[key], spoken[monitor.samples.size] = (code, monitor), None
        hear(monkeypatch, script, duration)
        spoken[monitor.code] = speech.transcribe_chunk
    # Every call is heard with its own words, whatever the order the calls are served in.
    monkeypatch.setattr(speech, "transcribe_chunk",
                        lambda *given: spoken[gpu._caller.get().label](*given))
    return monitors


def test_three_calls_never_mix(sign_in, monkeypatch):
    client = sign_in("officer")
    scripts = {key: SCRIPT[key] for key in "ABC"}
    calls = place(client, monkeypatch, scripts)
    running = {key: True for key in calls}
    while any(running.values()):  # take turns, one chunk each
        for key, (_, monitor) in calls.items():
            running[key] = running[key] and advance(monitor)

    seen = {}
    for key, (code, monitor) in calls.items():
        call = session(client, monitor.code)
        assert call["telephone"]["code"] == code and call["state"] == "ended"
        said = " ".join(line["text"] for line in call["lines"])
        assert said == " ".join(scripts[key])
        seen[key] = {alert["alert_code"] for alert in call["alerts"]}
        listed = client.get("/api/alerts", params={"telephone": code}).json()["items"]
        assert {alert["code"] for alert in listed} == seen[key]
        for alert in listed:
            assert alert["telephone"]["code"] == code and alert["session_code"] == monitor.code
            assert alert["evidence"] in said or alert["evidence"].split(" … ")[0] in said
        history = client.get(f"/api/telephones/{code}").json()
        assert [c["session_code"] for c in history["calls"]] == [monitor.code]
        assert history["alert_count"] == len(seen[key])
        in_block = client.get("/api/alerts", params={
            "prison": "Test prison", "block": f"Block {key}"}).json()
        assert {a["code"] for a in in_block["items"]} == seen[key]
    assert seen["A"] and seen["C"] and not seen["B"]
    assert not seen["A"] & seen["C"]


def test_threads_of_several_calls_keep_their_own_words(sign_in, monkeypatch):
    """The real threads, side by side, with a slow card that serves one call at a time."""
    client = sign_in("officer")
    calls = place(client, monkeypatch, {key: SCRIPT[key] for key in "ACD"})
    inner, busy, worst = speech.transcribe_chunk, [], []

    def one_at_a_time(*given):
        with gpu.speech.turn():
            busy.append(1)
            worst.append(len(busy))
            time.sleep(0.01)
            busy.pop()
            return inner(*given)

    monkeypatch.setattr(speech, "transcribe_chunk", one_at_a_time)
    for _, monitor in calls.values():
        monitor.clock.now = monitor.clock.duration / 2
        monitor.run()
    time.sleep(0.3)
    for _, monitor in calls.values():
        monitor.clock.now = monitor.clock.duration
    until = time.monotonic() + 15
    while live._monitors and time.monotonic() < until:
        time.sleep(0.05)
    assert not live._monitors and max(worst) == 1
    for key, (code, monitor) in calls.items():
        call = session(client, monitor.code)
        assert call["state"] == "ended" and call["telephone"]["code"] == code
        assert " ".join(line["text"] for line in call["lines"]) == " ".join(SCRIPT[key])


def test_one_failing_call_leaves_the_other_alone(sign_in, monkeypatch):
    client = sign_in("officer")
    calls = place(client, monkeypatch, {"A": SCRIPT["A"], "C": SCRIPT["C"]})
    (_, broken), (_, healthy) = calls["A"], calls["C"]
    advance(broken), advance(healthy)
    broken.fail("The speech model stopped.")
    play_through(healthy)
    assert session(client, broken.code)["state"] == "failed"
    assert session(client, broken.code)["lines"]
    fine = session(client, healthy.code)
    assert fine["state"] == "ended" and len(fine["lines"]) == len(SCRIPT["C"])


def test_a_lost_feed_stops_the_call_and_is_written_down(sign_in, monkeypatch):
    client = sign_in("officer")
    [(code, monitor)] = place(client, monkeypatch, {"A": SCRIPT["A"]}).values()
    advance(monitor)
    feed = f"/api/telephones/{code}/feed"
    assert client.post(feed, json={"connected": False}).json()["call"]["state"] == "disconnected"
    assert not monitor.clock.running
    assert client.post(feed, json={"connected": False}).status_code == 409
    assert client.post(f"/api/live/{monitor.code}/pause").status_code == 409
    assert client.post(feed, json={"connected": True}).json()["status"] == "in_call"
    assert monitor.clock.running
    play_through(monitor)
    call = session(client, monitor.code)
    assert "feed was disconnected at 00:05" in call["notice"]
    assert " ".join(line["text"] for line in call["lines"]) == " ".join(SCRIPT["A"])


def test_alerts_of_calls_in_progress(sign_in, monkeypatch):
    client = sign_in("officer")
    [(code, monitor)] = place(client, monkeypatch, {"C": SCRIPT["C"]}).values()
    while not session(client, monitor.code)["alerts"]:
        advance(monitor)
    found = client.get("/api/alerts", params={"active_call": True}).json()["items"]
    assert found and {a["telephone"]["code"] for a in found} == {code}
    assert all(a["call_active"] for a in found)
    play_through(monitor)
    assert client.get("/api/alerts", params={"active_call": True}).json()["items"] == []


def test_queue_serves_emergencies_first_and_shows_who_waits():
    queue, order, first_in = gpu.Queue(), [], threading.Event()
    go = threading.Event()

    def work(label, rank):
        with gpu.on_behalf_of(gpu.Caller(label, rank)), queue.turn():
            order.append(label)
            if label == "first":
                first_in.set()
                go.wait(5)

    threads = [threading.Thread(target=work, args=("first", gpu.LIVE))]
    threads[0].start()
    first_in.wait(5)
    for n, (label, rank) in enumerate((
        ("recording", gpu.RECORDED), ("call", gpu.LIVE), ("later call", gpu.LIVE),
        ("emergency", gpu.EMERGENCY),
    ), start=1):
        threads.append(threading.Thread(target=work, args=(label, rank)))
        threads[-1].start()
        while len(queue._waiting) < n:
            time.sleep(0.005)
    assert [queue.position(x) for x in ("emergency", "call", "later call", "recording")] == [1, 2, 3, 4]
    assert queue.position("first") is None
    go.set()
    for thread in threads:
        thread.join(5)
    assert order == ["first", "emergency", "call", "later call", "recording"]


# --- Recordings, dashboard and reports --------------------------------------------------

def test_an_upload_belongs_to_its_telephone(sign_in):
    client, code = sign_in("officer"), station()
    row = upload(client, telephone_code=code, location="").json()
    assert row["telephone"]["code"] == code and row["location"] == "Test booth"
    assert client.get(f"/api/recordings/{row['code']}").json()["telephone"]["block"] == "Test block"
    listed = client.get("/api/recordings", params={"telephone": code}).json()
    assert [r["code"] for r in listed["items"]] == [row["code"]]
    assert upload(client, telephone_code="NOPE").status_code == 422


def test_dashboard_by_telephone_and_block(sign_in):
    client = sign_in("superintendent")
    everything = client.get("/api/dashboard/overview").json()
    one = client.get("/api/dashboard/overview", params={"telephone": "PHONE-001"}).json()
    block = client.get("/api/dashboard/overview", params={
        "prison": "Demo Facility North", "block": "Block A"}).json()
    total = "recordings_analyzed"
    assert 0 < one["kpis"][total]["value"] < block["kpis"][total]["value"] < everything["kpis"][total]["value"]
    assert one["kpis"]["flagged_conversations"] <= one["kpis"]["total_alerts"]["value"]
    counts = everything["telephones"]
    assert counts["active"] + counts["inactive"] == counts["total"]
    assert counts["connected"] + counts["disconnected"] == counts["active"]


def test_reports_add_up_and_hide_titles(sign_in):
    client = sign_in("superintendent")
    period = {"start": str((utcnow() - timedelta(days=80)).date())}
    report = client.get("/api/reports", params=period).json()
    alerts = client.get("/api/alerts", params=period).json()["total"]
    for part in ("telephones", "blocks"):
        assert sum(row["alerts"] for row in report[part]) == alerts
    assert sum(row["total"] for row in report["categories"]) == alerts
    assert len(report["categories"]) == 7 and report["officers"] and report["incidents"]
    assert report["incidents"][0]["title"]
    assert sign_in("admin").get("/api/reports", params=period).json()["incidents"][0]["title"] is None
    for section in ("telephones", "blocks", "categories", "pending", "incidents", "officers", "monitoring"):
        reply = client.get(f"/api/reports/{section}.csv", params=period)
        assert reply.status_code == 200 and "Title" not in reply.text.splitlines()[0]
        assert len(reply.text.splitlines()) == len(report[section]) + 1
    one = client.get("/api/reports", params={**period, "telephone": "PHONE-002"}).json()
    assert [row["telephone_code"] for row in one["telephones"]] == ["PHONE-002"]
    assert client.get("/api/reports/passwords.csv").status_code == 422


# --- Encryption -------------------------------------------------------------------------

def test_conversation_text_and_audio_are_unreadable_on_disk(sign_in, monkeypatch):
    client = sign_in("officer")
    [(code, monitor)] = place(client, monkeypatch, {"C": SCRIPT["C"]}).values()
    play_through(monitor)
    with engine.connect() as raw:
        for query in ("SELECT text FROM transcript_segments", "SELECT evidence FROM alerts",
                      "SELECT reasoning FROM alerts", "SELECT findings FROM conversation_analyses",
                      "SELECT summary FROM recordings WHERE summary IS NOT NULL"):
            values = raw.execute(text(query)).scalars().all()
            assert values and all(str(v).startswith("enc1:") for v in values), query
    with SessionLocal() as db:
        name = db.scalar(select(Recording.storage_name).where(Recording.id == monitor.recording_id))
    on_disk = (get_settings().audio_dir / name).read_bytes()
    assert b"RIFF" not in on_disk[:200] and on_disk.startswith(crypto.FILE_MARK)
    found = client.get("/api/recordings", params={"q": "LIPS are turning"}).json()["items"]
    assert call_code(client, monitor) in [r["code"] for r in found]


def call_code(client, monitor):
    return session(client, monitor.code)["recording_code"]


def test_audio_can_be_played_from_anywhere(sign_in):
    client = sign_in("officer")
    sound = ramp(9)  # longer than several encrypted pieces
    url = f"/api/recordings/{upload(client, sound).json()['code']}/audio"
    assert client.get(url).content == sound
    size = len(sound)
    for given, start, end in (
        ("bytes=0-", 0, size), ("bytes=65530-65545", 65530, 65546), ("bytes=200000-", 200000, size),
        ("bytes=-10", size - 10, size), ("bytes=65536-65536", 65536, 65537),
    ):
        part = client.get(url, headers={"Range": given})
        assert part.status_code == 206 and part.content == sound[start:end], given
        assert part.headers["content-range"] == f"bytes {start}-{end - 1}/{size}"
    assert client.get(url, headers={"Range": f"bytes={size}-"}).status_code == 416


def test_a_changed_file_or_a_wrong_key_is_noticed(tmp_path, monkeypatch):
    path = tmp_path / "sound"
    crypto.write_file(path, b"a" * 100_000)
    damaged = bytearray(path.read_bytes())
    damaged[-5] ^= 1
    path.write_bytes(damaged)
    with pytest.raises(crypto.KeyProblem):
        crypto.read_file(path)
    sealed = crypto.seal("secret")
    monkeypatch.setattr(get_settings(), "data_encryption_key", crypto.new_key())
    with pytest.raises(crypto.KeyProblem):
        crypto.unseal(sealed)
    monkeypatch.setattr(get_settings(), "data_encryption_key", "")
    with pytest.raises(crypto.KeyProblem, match="setup_env"):
        crypto.seal("x")


def test_old_plain_rows_are_readable_and_get_encrypted(sign_in):
    from app import encrypt_data

    client = sign_in("officer")
    code = upload(client).json()["code"]
    with SessionLocal() as db:
        number, name = db.execute(
            select(Recording.id, Recording.storage_name).where(Recording.code == code)).one()
        db.execute(text("INSERT INTO transcript_segments (recording_id, position, start_seconds, "
                        "end_seconds, text) VALUES (:n, 0, 0, 1, 'an old plain line')"), {"n": number})
        db.commit()
    path = get_settings().audio_dir / name
    plain = crypto.read_file(path)
    path.write_bytes(plain)
    assert client.get(f"/api/recordings/{code}").json()["lines"][0]["text"] == "an old plain line"
    assert client.get(f"/api/recordings/{code}/audio").content == plain
    assert encrypt_data.encrypt_rows()["transcript_segments"] == 1
    assert encrypt_data.encrypt_files() == 1
    assert sum(encrypt_data.encrypt_rows().values()) == 0 == encrypt_data.encrypt_files()
    assert crypto.is_sealed_file(path)
    assert client.get(f"/api/recordings/{code}").json()["lines"][0]["text"] == "an old plain line"
    assert client.get(f"/api/recordings/{code}/audio").content == plain


# --- Retention --------------------------------------------------------------------------

def test_retention_deletes_only_what_is_finished_and_old(sign_in):
    admin = sign_in("admin")
    old = utcnow() - timedelta(days=4000)
    with SessionLocal() as db:
        made = {}
        for key, status in (("closed", "resolved"), ("open", "pending"), ("none", None)):
            recording = Recording(
                code=f"OLD-{key}", title=key, source="upload", status=RecordingStatus.COMPLETED,
                recorded_at=old, summary="s", is_demo=True,
                segments=[TranscriptSegment(position=0, start_seconds=0, end_seconds=1, text="old words")])
            if status:
                recording.alerts = [Alert(
                    code=f"OLD-{key}", category="abusive_language", priority="low", status=status,
                    evidence="old words", start_seconds=0, end_seconds=1, reasoning="r",
                    uncertainties=[], analysis_engine="demo-seed", is_demo=True)]
            db.add(recording)
        db.commit()
    assert admin.get("/api/settings").json()["retention"]["enabled"] is False
    assert admin.post("/api/settings/retention/run").json() == {"deleted": 0}  # off by default
    assert admin.get("/api/settings/retention/preview", params={"days": 3650}).json() == {"due": 2}
    assert admin.post("/api/settings/retention", json={"enabled": True, "days": 5}).status_code == 422
    saved = admin.post("/api/settings/retention", json={"enabled": True, "days": 3650}).json()
    assert saved["retention"]["due_now"] == 2 and saved["retention"]["changed_by"]
    try:
        assert admin.post("/api/settings/retention/run").json() == {"deleted": 2}
    finally:
        admin.post("/api/settings/retention", json={"enabled": False, "days": 365})
    officer = sign_in("officer")
    gone, kept = (officer.get(f"/api/recordings/OLD-{key}").json() for key in ("closed", "open"))
    assert gone["lines"] == [] and "retention" in gone["notice"] and gone["summary"] is None
    assert kept["lines"][0]["text"] == "old words"
    assert "retention" in officer.get("/api/alerts/OLD-closed").json()["evidence"]
    assert officer.post("/api/recordings/OLD-closed/process").status_code == 409
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog).where(
            AuditLog.action == "recording.content_deleted", AuditLog.entity_id == "OLD-closed"))
