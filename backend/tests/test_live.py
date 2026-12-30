"""Simulated live monitoring: chunks, context, one alert per concern, control and access.

Speech recognition is replaced by a stand-in that only "hears" the part of a script that lies in
the audio it is given, and cuts a sentence off where the audio ends. That is what makes chunk
edges testable. The real model is checked separately on the scenario recordings.
"""

import io
import json
import struct
import wave

import anthropic
import httpx2
import pytest
from conftest import station
from sqlalchemy import func, select
from starlette.websockets import WebSocketDisconnect
from test_recordings import found, upload

from app.core.config import get_settings
from app.db import SessionLocal
from app.models import Alert, AuditLog, Category, LiveFeedSession, Recording
from app.scenarios import SCENARIOS
from app.services import analysis, audio_files, concerns, live, speech
from app.services.analysis import claude
from app.services.speech import SpeechUnavailable, SpokenLine, Transcript

SCRIPT = {scenario.key: [text for _, text in scenario.lines] for scenario in SCENARIOS}
LINE, GAP = 3.4, 0.6  # seconds per spoken line and between two lines
RULES = analysis.RULES_ENGINE


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    """No session and no memory of Claude survives from one test to the next."""
    monkeypatch.setattr(live, "_monitors", {})
    monkeypatch.setattr(analysis, "_latest", None)


class StillClock:
    """A clock the test moves by hand."""

    def __init__(self, duration):
        self.duration, self.now, self.running = duration, 0.0, True

    def read(self):
        return min(self.duration, self.now)

    def stop(self):
        self.running = False

    def start(self):
        self.running = True


def ramp(seconds: float) -> bytes:
    """Audio whose loudness tells where in the file it was taken from."""
    count, buffer = int(16_000 * seconds), io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(16_000)
        out.writeframes(b"".join(struct.pack("<h", int(32_000 * i / count)) for i in range(count)))
    return buffer.getvalue()


def timed(texts, length=LINE):
    return [(i * (length + GAP), i * (length + GAP) + length, text) for i, text in enumerate(texts)]


def hear(monkeypatch, script, duration):
    def transcribe(samples, language, earlier):
        offset = float(samples[0]) * 32768 / 32_000 * duration
        edge, lines = offset + samples.size / 16_000, []
        for start, end, text in script:
            first, last = max(start, offset), min(end, edge)
            if last - first < 0.1:
                continue
            words, spoken = text.split(), end - start
            heard = words[round(len(words) * (first - start) / spoken):
                          round(len(words) * (last - start) / spoken)]
            if heard:
                lines.append(SpokenLine(
                    round(first - offset, 2), round(last - offset, 2), " ".join(heard), None))
        return Transcript(language or "en", lines, "test-model", None)

    monkeypatch.setattr(speech, "transcribe_chunk", transcribe)


def begin(client, monkeypatch, texts, length=LINE):
    """Upload matching audio, start a session on it, and take over its clock."""
    script = timed(texts, length)
    duration = script[-1][1] + 1
    hear(monkeypatch, script, duration)
    code = upload(client, ramp(duration)).json()["code"]
    reply = client.post("/api/live", json={"telephone_code": station(), "recording_code": code})
    assert reply.status_code == 201, reply.text
    monitor = live.find(reply.json()["code"])
    monitor.clock = StillClock(monitor.clock.duration)
    return monitor, script


def advance(monitor, seconds=5.0) -> bool:
    """One chunk and, when there are new lines, one reading. False at the end."""
    monitor.clock.now += seconds
    before = len(monitor.lines)
    more = monitor.listen()
    if more and len(monitor.lines) > before:
        monitor.think(final=False)
    if not more:
        monitor.think(final=True)
        monitor.finish()
    return more


def play_through(monitor):
    while advance(monitor):
        pass


def session(client, code):
    return client.get(f"/api/live/{code}").json()


def claude_says(monkeypatch, *answers):
    """Real SDK, canned network. Each answer is a result, a status code or an exception."""
    sent, waiting = [], list(answers)

    def handler(request):
        sent.append(json.loads(request.content)["messages"][0]["content"])
        reply = waiting.pop(0) if len(waiting) > 1 else waiting[0]
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, int):
            return httpx2.Response(reply, json={
                "type": "error", "error": {"type": "api_error", "message": "no"}})
        body = {"summary": "s", "findings": [], "considered": [], **reply}
        return httpx2.Response(200, json={
            "id": "msg", "type": "message", "role": "assistant", "model": "claude-opus-5-6",
            "content": [{"type": "text", "text": json.dumps(body)}],
            "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        })

    monkeypatch.setattr(get_settings(), "ai_provider", "claude")
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "test-key")
    monkeypatch.setattr(claude, "_client", lambda: anthropic.Anthropic(
        api_key="test-key", max_retries=0, base_url="https://example.invalid",
        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)),
    ))
    return sent


def audited(code, action):
    with SessionLocal() as db:
        return db.scalars(select(AuditLog).where(
            AuditLog.entity_id == code, AuditLog.action == action)).all()


# --- Choosing audio ---------------------------------------------------------------------

def test_sources_are_only_prerecorded_audio(sign_in):
    client = sign_in("officer")
    code = upload(client).json()["code"]
    offered = client.get("/api/live/sources").json()
    assert [s["key"] for s in offered["scenarios"]] == list("ABCDEFGHIJKL")
    assert [s["key"] for s in offered["scenarios"] if s["two_channels"]] == list("GHIJKL")
    assert all(s["duration_seconds"] > 10 for s in offered["scenarios"])
    assert code in [r["code"] for r in offered["recordings"]]
    assert "REC-2026-0001" not in [r["code"] for r in offered["recordings"]]  # has no audio


@pytest.mark.parametrize("body, status", [
    ({}, 422), ({"scenario": "A", "recording_code": "REC-2026-0001"}, 422),
    ({"scenario": "Z"}, 404), ({"recording_code": "REC-0"}, 404),
    ({"recording_code": "REC-2026-0001"}, 409),
])
def test_a_session_needs_one_usable_source(sign_in, body, status):
    assert sign_in("officer").post(
        "/api/live", json={"telephone_code": station(), **body}).status_code == status


def test_limits_leave_no_files_behind(sign_in, monkeypatch):
    client, folder = sign_in("officer"), get_settings().audio_dir
    folder.mkdir(parents=True, exist_ok=True)
    before = set(folder.iterdir())
    monkeypatch.setattr(get_settings(), "max_live_minutes", 0)
    assert "up to 0 minutes" in client.post("/api/live", json={"telephone_code": station(), "scenario": "A"}).json()["detail"]
    monkeypatch.setattr(get_settings(), "max_live_minutes", 15)
    monkeypatch.setattr(get_settings(), "max_live_sessions", 1)
    assert set(folder.iterdir()) == before
    assert client.post("/api/live", json={"telephone_code": station(), "scenario": "A"}).status_code == 201
    assert client.post("/api/live", json={"telephone_code": station(), "scenario": "B"}).status_code == 409


def test_a_run_is_a_labelled_record_of_its_own(sign_in):
    client = sign_in("officer")
    first, second = (client.post("/api/live", json={"telephone_code": station(), "scenario": "D"}).json() for _ in range(2))
    assert first["recording_code"] != second["recording_code"]
    assert first["state"] == "running" and first["is_demo"] and len(first["waveform"]) == 800
    recording = client.get(f"/api/recordings/{first['recording_code']}").json()
    assert recording["source"] == "simulated_live" and recording["is_demo"]
    assert client.get(f"/api/recordings/{first['recording_code']}/audio").status_code == 200
    (entry,) = audited(first["code"], "live.started")
    assert entry.detail["source"] == "scenario D" and entry.detail["authorization"]


# --- Chunks -------------------------------------------------------------------------------

def test_lines_appear_step_by_step_complete_and_in_order(sign_in, monkeypatch):
    client = sign_in("officer")
    monitor, script = begin(client, monkeypatch, SCRIPT["D"])
    counts, drafts = [], []
    while advance(monitor):
        now = session(client, monitor.code)
        counts.append(len(now["lines"]))
        drafts.append(now["draft"])
        # Never a cut-off sentence, a repeated one or one out of order.
        assert [line["text"] for line in now["lines"]] == [t for _, _, t in script][:counts[-1]]
        assert now["state"] == "running"
    assert counts[0] < counts[2] < counts[-1] and any(drafts)
    done = session(client, monitor.code)
    assert (done["state"], done["end_reason"], done["draft"]) == ("ended", "finished", None)
    assert [line["position"] for line in done["lines"]] == list(range(len(script)))
    for line, (start, end, text) in zip(done["lines"], script, strict=True):
        assert line["text"] == text
        assert line["start_seconds"] == pytest.approx(start, abs=0.05)
        assert line["end_seconds"] == pytest.approx(end, abs=0.05)
    recording = client.get(f"/api/recordings/{done['recording_code']}").json()
    assert recording["status"] == "completed" and recording["stage"] is None
    assert len(recording["lines"]) == len(script)


def test_a_sentence_longer_than_a_chunk_stays_whole(sign_in, monkeypatch):
    long = " ".join(f"word{i}" for i in range(40))
    monitor, _ = begin(sign_in("officer"), monkeypatch, ["Hello.", long, "Goodbye."], length=13)
    play_through(monitor)
    assert [line.text for line in monitor.lines] == ["Hello.", long, "Goodbye."]


def test_speech_without_a_pause_cannot_stall_a_session(sign_in, monkeypatch):
    endless = " ".join(f"word{i}" for i in range(200))
    monitor, _ = begin(sign_in("officer"), monkeypatch, [endless], length=70)
    play_through(monitor)
    heard = " ".join(line.text for line in monitor.lines).split()
    assert len(monitor.lines) >= 2 and heard == endless.split()


def spoken(*times):
    return [SpokenLine(start, end, f"line {start}", None) for start, end in times]


@pytest.mark.parametrize("lines, edge, must_move_on, complete", [
    ([], 10, False, 0),
    ([(0, 3), (4, 8)], 10, False, 2),  # silence before the edge: all complete
    ([(0, 3), (4, 9.8)], 10, False, 1),  # the last line may go on
    ([(0, 3), (3.1, 6), (6.1, 9.9)], 10, False, 0),  # no pause to cut in, so wait
    ([(0, 3), (4, 6), (6.1, 9.9)], 10, False, 1),  # back to the last real pause
    ([(0, 9), (9.2, 20), (20.1, 27.9)], 28, True, 1),  # must move on: the longest pause
    ([(0, 27.9)], 28, True, 1),
])
def test_chunks_are_only_cut_in_silence(lines, edge, must_move_on, complete):
    assert live._complete_lines(spoken(*lines), edge, must_move_on) == complete


def test_one_breath_of_the_model_is_split_at_pauses():
    class Word:
        def __init__(self, start, end, word):
            self.start, self.end, self.word = start, end, word
            self.probability = 0.9

    class Segment:
        words = [Word(0, .5, " hold"), Word(.5, .9, " the"), Word(1, 1.4, " door"),
                 Word(2.2, 2.5, " what"), Word(2.5, 3, " if")]

    assert [(line.start, line.end, line.text) for line in speech._split(Segment)] == [
        (0, 1.4, " hold the door"), (2.2, 3, " what if")]


def test_silence_ends_without_an_alert(sign_in, monkeypatch):
    client = sign_in("officer")
    monitor, _ = begin(client, monkeypatch, ["Hello there."])
    monkeypatch.setattr(speech, "transcribe_chunk", lambda *_: Transcript(None, [], "m", "Nothing."))
    play_through(monitor)
    done = session(client, monitor.code)
    assert done["state"] == "ended" and done["lines"] == [] and done["alerts"] == []
    assert "No speech was found" in done["notice"]


# --- Context, with the development rules -------------------------------------------------------

def test_scenario_d_is_only_flagged_once_its_meaning_is_clear(sign_in, monkeypatch):
    client = sign_in("officer")
    monitor, _ = begin(client, monkeypatch, SCRIPT["D"])
    turning_point = 6  # "Then we corner him by the stairs."
    while advance(monitor):
        now = session(client, monitor.code)
        assert bool(now["alerts"]) == (len(now["lines"]) > turning_point)
    (alert,) = session(client, monitor.code)["alerts"]
    assert (alert["category"], alert["priority"]) == ("planned_violence", "critical")
    assert alert["lines"] == [turning_point] and "corner him" in alert["evidence"]
    assert alert["start_seconds"] == pytest.approx(turning_point * (LINE + GAP), abs=0.05)
    assert alert["analysis_engine"] == RULES and alert["recommended_review"]


@pytest.mark.parametrize("key, expected", [
    ("A", ["threatening_statement"]), ("B", []), ("C", ["emergency_distress"]),
])
def test_the_other_scenarios_live(sign_in, monkeypatch, key, expected):
    client = sign_in("officer")
    monitor, _ = begin(client, monkeypatch, SCRIPT[key])
    play_through(monitor)
    done = session(client, monitor.code)
    assert [a["category"] for a in done["alerts"]] == expected
    if key == "B":
        assert done["readings"][-1]["considered"]


# --- Context, with Claude ------------------------------------------------------------------------

def test_claude_sees_the_whole_conversation_each_time(sign_in, monkeypatch):
    client = sign_in("officer")
    sent = claude_says(
        monkeypatch,
        {"unclear": [{"category": "prohibited_activity", "lines": [1], "reason": "No item named."}]},
        {"findings": [found(category="planned_violence", lines=[1], priority="medium")]},
        {"findings": [found(category="planned_violence", lines=[2, 3], priority="critical",
                            continues=1, recommended_review="Listen for the place.")]},
    )
    monitor, _ = begin(client, monkeypatch, ["One.", "Two.", "Three.", "Four.", "Five."])
    advance(monitor, 8.5)
    now = session(client, monitor.code)
    assert now["alerts"] == [] and now["readings"][0]["unclear"][0]["reason"] == "No item named."
    assert "still going on" in sent[0] and "One." in sent[0] and "Three." not in sent[0]

    advance(monitor, 4)
    (early,) = session(client, monitor.code)["alerts"]
    assert early["lines"] == [1] and early["priority"] == "medium"

    play_through(monitor)
    assert all("One." in request for request in sent)
    assert '"concern": 1' in sent[2] and '"lines": [1]' in sent[2]
    assert "conversation is over" in sent[-1] and "still going on" not in sent[-1]
    (alert,) = session(client, monitor.code)["alerts"]
    assert alert["alert_code"] == early["alert_code"]
    assert alert["lines"] == [1, 2, 3] and alert["priority"] == "critical"
    assert alert["recommended_review"] == "Listen for the place."
    history = client.get(f"/api/alerts/{alert['alert_code']}").json()["actions"]
    assert [a["action"] for a in history] == ["created", "updated"]
    assert "medium to critical" in history[1]["note"] and history[1]["actor"] is None


def test_the_same_passage_read_differently_stays_one_alert(sign_in, monkeypatch):
    client = sign_in("officer")
    claude_says(monkeypatch, {"findings": [found(category="threatening_statement", lines=[1])]},
                {"findings": [found(category="intimidation_coercion", lines=[1, 2])]})
    monitor, _ = begin(client, monkeypatch, ["One.", "Two.", "Three.", "Four."])
    advance(monitor, 8.5)
    play_through(monitor)
    (alert,) = session(client, monitor.code)["alerts"]
    assert alert["category"] == "intimidation_coercion" and alert["lines"] == [1, 2]


def test_two_different_concerns_stay_two_alerts(sign_in, monkeypatch):
    client = sign_in("officer")
    claude_says(monkeypatch, {"findings": [
        found(category="threatening_statement", lines=[1]),
        found(category="emergency_distress", lines=[1], priority="critical"),
    ]})
    monitor, _ = begin(client, monkeypatch, ["One.", "Two.", "Three.", "Four."])
    advance(monitor, 8.5)
    play_through(monitor)
    assert len(session(client, monitor.code)["alerts"]) == 2


def test_an_alert_under_review_is_never_rewritten(sign_in, monkeypatch):
    client = sign_in("officer")
    claude_says(monkeypatch, {"findings": [found(lines=[1], priority="medium")]},
                {"findings": [found(lines=[1, 2, 3], priority="critical", continues=1)]})
    monitor, _ = begin(client, monkeypatch, ["One.", "Two.", "Three.", "Four."])
    advance(monitor, 8.5)
    code = session(client, monitor.code)["alerts"][0]["alert_code"]
    client.post(f"/api/alerts/{code}/remarks", json={"body": "Listening now."})
    play_through(monitor)
    (alert,) = session(client, monitor.code)["alerts"]
    assert alert["lines"] == [1] and alert["priority"] == "medium"


def test_an_alert_stays_open_when_the_analysis_changes_its_mind(sign_in, monkeypatch):
    client = sign_in("officer")
    claude_says(monkeypatch, {"findings": [found(lines=[1])]},
                {"considered": [{"lines": [1], "reason": "They were rehearsing a play."}]})
    monitor, _ = begin(client, monkeypatch, ["One.", "Two.", "Three."])
    advance(monitor, 8.5)
    play_through(monitor)
    (alert,) = session(client, monitor.code)["alerts"]
    assert alert["status"] == "pending"
    notes = [a["note"] for a in client.get(f"/api/alerts/{alert['alert_code']}").json()["actions"]]
    assert notes.count(concerns.WITHDRAWN) == 1


@pytest.mark.parametrize("failure, expected", [
    (429, "rate limited"), (529, "error (529)"),
    (httpx2.ReadTimeout("slow"), "did not answer in time"),
    (httpx2.ConnectError("offline"), "could not be reached"),
])
def test_a_claude_failure_is_shown_and_the_next_reading_recovers(
    sign_in, monkeypatch, failure, expected
):
    client = sign_in("officer")
    claude_says(monkeypatch, failure, {})
    monitor, _ = begin(client, monkeypatch, ["One.", "Two.", "Three.", "Four."])
    advance(monitor, 8.5)
    assert client.get("/api/intelligence/engine").json()["state"] == "failing"
    play_through(monitor)
    readings = session(client, monitor.code)["readings"]
    assert readings[0]["failed"] and expected in readings[0]["note"]
    assert readings[0]["engine"] == "claude-opus-5-6"  # nothing else answered in its place
    assert readings[-1]["engine"] == "claude-opus-5-6" and readings[-1]["note"] is None
    assert client.get("/api/intelligence/engine").json()["state"] == "working"


@pytest.mark.parametrize("category", list(Category))
def test_every_category_reaches_the_alert_center(sign_in, monkeypatch, category):
    client = sign_in("officer")
    claude_says(monkeypatch, {"findings": [found(category=category.value, lines=[1])]})
    monitor, _ = begin(client, monkeypatch, ["One.", "Two."])
    play_through(monitor)
    (raised,) = session(client, monitor.code)["alerts"]
    alert = client.get(f"/api/alerts/{raised['alert_code']}").json()
    assert alert["category"] == category and alert["status"] == "pending"
    assert alert["analysis_engine"] == "claude-opus-5-6" and alert["requires_human_review"]
    assert alert["evidence"] == "Two." and alert["recommended_review"]
    assert alert["verdict"] is None and alert["incident_code"] is None


# --- Whether Claude really works -----------------------------------------------------------------

def test_the_status_never_claims_claude_before_it_answered(sign_in, monkeypatch):
    client = sign_in("admin")

    def part():
        parts = client.get("/api/system/health").json()["components"]
        return next(p for p in parts if p["key"] == "analysis")

    assert client.get("/api/intelligence/engine").json()["state"] == "not_configured"
    assert client.post("/api/intelligence/engine/check").json()["state"] == "not_configured"
    assert part()["status"] == "not_configured"

    monkeypatch.setattr(get_settings(), "ai_provider", "claude")
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "test-key")
    assert client.get("/api/intelligence/engine").json()["state"] == "unchecked"
    assert part()["status"] == "degraded"

    status, asked = 401, []

    def handler(request):
        asked.append((request.method, request.url.path))
        if status != 200:
            return httpx2.Response(status, json={
                "type": "error", "error": {"type": "authentication_error", "message": "bad"}})
        return httpx2.Response(200, json={
            "id": "claude-opus-5-6", "type": "model", "display_name": "x",
            "created_at": "2026-01-01T00:00:00Z"})

    monkeypatch.setattr(claude, "_client", lambda: anthropic.Anthropic(
        api_key="test-key", max_retries=0, base_url="https://example.invalid",
        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)),
    ))
    failed = client.post("/api/intelligence/engine/check").json()
    assert failed["state"] == "failing" and "rejected the API key" in failed["detail"]
    status = 200
    assert client.post("/api/intelligence/engine/check").json()["state"] == "working"
    assert part()["status"] == "operational"
    assert set(asked) == {("GET", "/v1/models/claude-opus-5-6")}  # no conversation was sent


def test_an_account_without_credits_is_explained(monkeypatch):
    claude_says(monkeypatch, 400)
    monkeypatch.setattr(claude, "_client", lambda: anthropic.Anthropic(
        api_key="k", max_retries=0, base_url="https://example.invalid",
        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(
            lambda request: httpx2.Response(400, json={"type": "error", "error": {
                "type": "invalid_request_error",
                "message": "Your credit balance is too low to access the Anthropic API."}}))),
    ))
    outcome = analysis.analyze([analysis.Line(0, 0, 1, "Hello.", None)], "en")
    assert outcome.status == "failed" and "no credits" in outcome.note


# --- Control ---------------------------------------------------------------------------------------

def test_pause_resume_and_stop(sign_in, monkeypatch):
    client = sign_in("officer")
    monitor, script = begin(client, monkeypatch, SCRIPT["D"])
    path = f"/api/live/{monitor.code}"
    advance(monitor, 6)
    assert client.post(f"{path}/resume").status_code == 409
    assert client.post(f"{path}/pause").json()["state"] == "paused"
    assert client.post(f"{path}/pause").status_code == 409 and not monitor.clock.running
    assert client.post(f"{path}/resume").json()["state"] == "running" and monitor.clock.running
    advance(monitor, 6)
    assert client.post(f"{path}/stop").json()["state"] == "finishing"
    assert client.post(f"{path}/pause").status_code == 409
    play_through(monitor)
    done = client.get(path).json()
    assert (done["state"], done["end_reason"]) == ("ended", "stopped")
    assert done["heard_seconds"] < done["duration_seconds"]
    assert 0 < len(done["lines"]) < len(script) and "stopped after" in done["notice"]
    # Stopped in the middle of a sentence: half of it must not become a record.
    kept = [line["text"] for line in done["lines"]]
    assert kept == [text for _, _, text in script][:len(kept)]
    assert "was left out" in done["notice"] and done["draft"] is None
    assert client.post(f"{path}/stop").status_code == 409
    for action in ("started", "paused", "resumed", "stopped"):
        (entry,) = audited(monitor.code, f"live.{action}")
        assert entry.user_id is not None
    (ended,) = audited(monitor.code, "live.ended")
    assert ended.user_id is None and ended.detail["reason"] == "stopped"


def test_only_the_starter_or_a_senior_officer_controls_a_session(sign_in, monkeypatch):
    monitor, _ = begin(sign_in("officer"), monkeypatch, SCRIPT["B"])
    colleague, path = sign_in("officer2"), f"/api/live/{monitor.code}"
    assert colleague.get(path).json()["can_control"] is False
    assert colleague.post(f"{path}/stop").status_code == 403
    (refused,) = audited(monitor.code, "live.refused")
    assert refused.success is False
    assert sign_in("superintendent").post(f"{path}/pause").status_code == 200


def test_analysts_and_strangers_get_nothing(sign_in, anonymous, monkeypatch):
    monitor, _ = begin(sign_in("officer"), monkeypatch, SCRIPT["C"])
    path = f"/api/live/{monitor.code}"
    analyst = sign_in("analyst")
    for client, status in ((analyst, 403), (anonymous, 401)):
        for url in ("/api/live", "/api/live/sources", path, f"{path}/sound?start=0&seconds=1"):
            assert client.get(url).status_code == status
        for url in ("/api/live", f"{path}/pause", f"{path}/resume", f"{path}/stop"):
            assert client.post(url, json={"scenario": "A"}).status_code == status
        with pytest.raises(WebSocketDisconnect), client.websocket_connect(f"{path}/stream"):
            pass
    # While people talk, the call is not yet a stored conversation.
    with SessionLocal() as db:
        recording = db.scalar(select(Recording.code).join(Recording.live_session)
                              .where(LiveFeedSession.code == monitor.code))
    assert analyst.get(f"/api/recordings/{recording}").status_code == 404
    play_through(monitor)
    assert analyst.get(f"/api/recordings/{recording}").status_code == 200


def test_a_foreign_website_cannot_open_the_stream(sign_in, monkeypatch):
    client = sign_in("officer")
    monitor, _ = begin(client, monkeypatch, SCRIPT["B"])
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(
        f"/api/live/{monitor.code}/stream", headers={"Origin": "https://evil.example"}
    ):
        pass


# --- Failures -----------------------------------------------------------------------------------------

def test_a_speech_failure_keeps_what_was_heard(sign_in, monkeypatch):
    client = sign_in("officer")
    monitor, _ = begin(client, monkeypatch, SCRIPT["D"])
    advance(monitor, 9)
    kept = len(monitor.lines)

    def broken(*_):
        raise SpeechUnavailable("The speech model is not downloaded.")

    monkeypatch.setattr(speech, "transcribe_chunk", broken)
    monitor.clock.now += 6
    monitor._keep_listening()
    failed = session(client, monitor.code)
    assert failed["state"] == "failed" and "not downloaded" in failed["error_message"]
    assert len(failed["lines"]) == kept > 0
    recording = client.get(f"/api/recordings/{failed['recording_code']}").json()
    assert recording["status"] == "failed" and len(recording["lines"]) == kept
    assert audited(monitor.code, "live.failed")[0].success is False


def test_a_restart_does_not_leave_sessions_running(sign_in, monkeypatch):
    client = sign_in("officer")
    code = client.post("/api/live", json={"telephone_code": station(), "scenario": "A"}).json()["code"]
    monkeypatch.setattr(live, "_monitors", {})
    monkeypatch.setattr(get_settings(), "run_worker", True)
    live.recover()
    after = session(client, code)
    assert after["state"] == "failed" and "server stopped" in after["error_message"]
    with SessionLocal() as db:
        active = select(func.count()).select_from(LiveFeedSession).where(
            LiveFeedSession.status == "active")
        assert db.scalar(active) == 0


# --- The real threads, faster than life ------------------------------------------------------------------

def test_a_viewer_follows_a_session_from_start_to_end(sign_in, monkeypatch):
    client = sign_in("officer")
    script = timed(SCRIPT["D"])
    duration = script[-1][1] + 1
    hear(monkeypatch, script, duration)
    source = upload(client, ramp(duration)).json()["code"]
    monkeypatch.setattr(live, "SPEED", 15)
    monkeypatch.setattr(live, "POLL_SECONDS", 0.01)
    monkeypatch.setattr(get_settings(), "run_worker", True)
    code = client.post("/api/live", json={"telephone_code": station(), "recording_code": source}).json()["code"]

    updates = []
    with client.websocket_connect(f"/api/live/{code}/stream") as stream:
        while not updates or updates[-1]["state"] not in ("ended", "failed"):
            updates.append(stream.receive_json())
    assert updates[-1]["state"] == "ended", updates[-1]["error_message"]
    # Each line is sent once, and they arrive over several updates.
    lines = []
    for update in updates:
        assert update["lines_from"] == len(lines)
        lines += update["lines"]
    assert [line["text"] for line in lines] == SCRIPT["D"]
    assert sum(bool(update["lines"]) for update in updates) >= 3
    first_alert = next(u for u in updates if u["alerts"])
    assert first_alert["state"] == "running", "the alert must arrive during the call"
    assert len(updates[-1]["alerts"]) == 1
    assert live.find(code) is None


def test_ending_a_sign_in_ends_the_stream(sign_in, monkeypatch):
    client = sign_in("officer")
    monitor, _ = begin(client, monkeypatch, SCRIPT["B"])
    with client.websocket_connect(f"/api/live/{monitor.code}/stream") as stream:
        assert stream.receive_json()["state"] == "running"
        assert client.post("/api/auth/logout").status_code < 300
        monitor.touch()
        with pytest.raises(WebSocketDisconnect):
            for _ in range(3):
                stream.receive_json()


# --- The rest of the product --------------------------------------------------------------------------------

def test_a_live_alert_goes_through_review_and_into_an_incident(sign_in, monkeypatch):
    officer = sign_in("officer")
    monitor, _ = begin(officer, monkeypatch, SCRIPT["C"])
    while not session(officer, monitor.code)["alerts"]:
        assert advance(monitor)
    # The officer does not have to wait for the call to end.
    code = session(officer, monitor.code)["alerts"][0]["alert_code"]
    (raised,) = audited(code, "alert.raised")
    assert raised.user_id is None and raised.detail["session"] == monitor.code

    def step(client, name, **body):
        reply = client.post(f"/api/alerts/{code}/{name}", json=body)
        assert reply.status_code == 200, reply.text
        return reply.json()

    assert step(officer, "acknowledge")["status"] == "acknowledged"
    play_through(monitor)
    assert len(session(officer, monitor.code)["alerts"]) == 1
    me = officer.get("/api/auth/me").json()["id"]
    step(officer, "assign", officer_id=me)
    step(officer, "remarks", body="Called the medical room.")
    assert step(officer, "escalate", reason="Needs a doctor now.")["status"] == "escalated"

    incident = officer.post("/api/incidents", json={
        "title": "Dormitory emergency", "alert_codes": [code]}).json()
    assert incident["status"] == "open" and incident["priority"] == "critical"
    officer.post(f"/api/incidents/{incident['code']}/start")
    senior = sign_in("superintendent")
    assert officer.post(f"/api/alerts/{code}/resolve", json={"note": "Closing."}).status_code == 403
    step(senior, "finding", verdict="confirmed", note="Heard a call for help.")
    assert step(senior, "resolve", note="A nurse attended.")["status"] == "resolved"
    asked = officer.post(f"/api/incidents/{incident['code']}/closure", json={"note": "All done."})
    assert asked.json()["closure_requested_at"]
    closed = senior.post(f"/api/incidents/{incident['code']}/resolve", json={"note": "Approved."})
    assert closed.json()["status"] == "resolved"
    assert step(senior, "reopen", reason="New information.")["status"] == "pending"
    assert senior.get(f"/api/incidents/{incident['code']}").json()["status"] == "in_progress"
    assert sign_in("admin").get("/api/audit", params={"area": "live", "q": monitor.code}).json()["total"] >= 2


def test_the_dashboard_counts_live_sessions_from_the_database(sign_in, monkeypatch):
    client = sign_in("superintendent")

    def kpis():
        return client.get("/api/dashboard/overview").json()["kpis"]

    before = kpis()
    monitor, _ = begin(sign_in("officer"), monkeypatch, SCRIPT["C"])
    assert kpis()["active_sessions"] == before["active_sessions"] + 1
    assert monitor.code in [row["code"] for row in client.get("/api/live").json()["active"]]
    play_through(monitor)
    after = kpis()
    assert after["active_sessions"] == before["active_sessions"]
    assert after["recordings_analyzed"]["value"] == before["recordings_analyzed"]["value"] + 1
    assert after["total_alerts"]["value"] == before["total_alerts"]["value"] + 1
    for name in ("critical", "emergency"):
        assert after[name] == {k: v + 1 for k, v in before[name].items()}
    with SessionLocal() as db:
        stored = db.scalar(select(func.count()).select_from(Alert).where(
            Alert.category == Category.EMERGENCY_DISTRESS,
            Alert.created_at >= db.scalar(select(func.min(Recording.recorded_at)))))
    assert after["emergency"]["value"] <= stored
    row = client.get("/api/live").json()["recent"][0]
    assert row["code"] == monitor.code and row["alert_count"] == 1
    latest = client.get("/api/dashboard/activity").json()
    assert ("live", monitor.code) in [(item["record"], item["code"]) for item in latest]


def test_the_scenario_files_can_be_decoded():
    for scenario in SCENARIOS:
        with live.scenario_path(scenario).open("rb") as file:
            assert audio_files.detect_format(file.read(16)).extension == "wav"


def test_the_claude_check_never_passes_without_claude(monkeypatch, capsys):
    from app import check_claude

    assert check_claude.main() == 1 and "nothing to check" in capsys.readouterr().out
    monkeypatch.setattr(analysis, "check_connection", lambda: analysis.Connection("working", ""))
    claude_says(monkeypatch, 529)  # a failure must not be counted
    assert check_claude.main() == 1 and "Claude: 0 of" in capsys.readouterr().out
    claude_says(monkeypatch, {})
    assert check_claude.main() == 1  # finding nothing is only right for the harmless ones
    shown = capsys.readouterr().out
    assert "as hoped  Film plot" in shown and "DIFFERS  Quiet despair" in shown
