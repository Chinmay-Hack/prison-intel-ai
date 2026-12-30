"""Upload, processing, evidence, playback and access limits. Speech recognition is replaced by
the scenario scripts here; the real model is checked separately on real audio files."""

import io
import json
import math
import struct
import wave
from pathlib import Path

import anthropic
import httpx2
import pytest
from sqlalchemy import inspect, select, text

from app import demo_content
from app.core.config import get_settings
from app.db import SessionLocal, create_schema, engine
from app.models import AuditLog, Recording
from app.scenarios import SCENARIOS
from app.services import analysis, pipeline, speech
from app.services.analysis import claude, rules
from app.services.speech import SpeechUnavailable, SpokenLine, Transcript

SCENARIO = {scenario.key: scenario for scenario in SCENARIOS}


def tone(seconds: float = 2.0) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(16_000)
        out.writeframes(b"".join(
            struct.pack("<h", int(9000 * math.sin(i / 12))) for i in range(int(16_000 * seconds))
        ))
    return buffer.getvalue()


def upload(client, content=None, filename="call.wav", **fields):
    data = {"title": "Test call", "authorization_reference": "TEST-ORDER-1", "is_demo": "true",
            "location": "Call booth 1", "language": "auto", **fields}
    return client.post(
        "/api/recordings", data={k: v for k, v in data.items() if v is not None},
        files={"file": (filename, content or tone(), "audio/wav")},
    )


def speak(monkeypatch, lines, language="en"):
    spoken = [SpokenLine(i * 4.0, i * 4.0 + 3.5, *line) for i, line in enumerate(lines)]
    monkeypatch.setattr(
        speech, "transcribe",
        lambda samples, language_, on_progress: Transcript(language, spoken, "test-model", None),
    )


def run(code: str) -> None:
    with SessionLocal() as db:
        recording_id = db.scalar(select(Recording.id).where(Recording.code == code))
    pipeline.process(recording_id)


def play(client, monkeypatch, key: str) -> dict:
    speak(monkeypatch, [(line, None) for _, line in SCENARIO[key].lines])
    code = upload(client, title=SCENARIO[key].title).json()["code"]
    run(code)
    return client.get(f"/api/recordings/{code}").json()


def stored_files() -> set[str]:
    return {path.name for path in get_settings().audio_dir.glob("*")}


# --- Upload ---------------------------------------------------------------------

def test_upload_is_stored_under_a_server_name_and_queued(sign_in):
    before = stored_files()
    reply = upload(sign_in("officer"), filename="../../evil name.wav")
    assert reply.status_code == 202, reply.text
    body = reply.json()
    assert body["status"] == "queued" and body["has_audio"] and body["is_demo"]
    assert body["duration_seconds"] == 2.0
    (created,) = stored_files() - before
    assert created.endswith(".wav") and "evil" not in created
    with SessionLocal() as db:
        entry = db.scalar(select(AuditLog).where(
            AuditLog.action == "recording.uploaded", AuditLog.entity_id == body["code"]
        ))
        assert entry.detail["authorization"] == "TEST-ORDER-1"


@pytest.mark.parametrize("content", [
    b"this is only text", b"RIFF\x10\x00\x00\x00WAVEnot really audio at all",
    b"#EXTM3U\n#EXTINF:1,\nfile:///c:/windows/win.ini\n", b"ID3" + b"\x00" * 400, b"\xff\xfb",
])
def test_files_that_are_not_audio_are_refused_and_not_kept(sign_in, content):
    before = stored_files()
    reply = upload(sign_in("officer"), content)
    assert reply.status_code == 422
    assert stored_files() == before


@pytest.mark.parametrize("fields", [
    {"authorization_reference": None}, {"authorization_reference": "  "}, {"title": " "},
    {"language": "fr"}, {"is_demo": None},
])
def test_upload_needs_its_details(sign_in, fields):
    reply = upload(sign_in("officer"), **fields)
    assert reply.status_code == 422
    assert next(iter(fields)).replace("_", " ") in reply.json()["detail"]


def test_upload_limits(sign_in, monkeypatch):
    client = sign_in("officer")
    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    assert upload(client, tone(4)).status_code == 413
    before = stored_files()
    assert upload(client, tone(1)).status_code == 422  # small enough to reach the file check
    assert stored_files() == before
    monkeypatch.setattr(get_settings(), "max_upload_mb", 100)
    monkeypatch.setattr(get_settings(), "max_audio_minutes", 0)
    assert "longer than" in upload(client).json()["detail"]


def test_who_may_upload_and_read(anonymous, sign_in):
    assert upload(anonymous).status_code == 401
    analyst = sign_in("analyst")
    assert upload(analyst).status_code == 403
    assert analyst.get("/api/recordings/upload-rules").status_code == 403
    assert analyst.post("/api/recordings/REC-2026-0001/process").status_code == 403
    assert analyst.get("/api/recordings/REC-2026-0001").status_code == 200
    for client in (sign_in("superintendent"), sign_in("admin")):
        assert upload(client).status_code == 403
    for path in ("", "/REC-2026-0001", "/REC-2026-0001/audio", "/upload-rules"):
        assert sign_in("admin").get(f"/api/recordings{path}").status_code == 403


# --- The three scenarios, start to finish ----------------------------------------

def test_scenario_a_raises_an_evidence_linked_alert(sign_in, monkeypatch):
    client = sign_in("officer")
    detail = play(client, monkeypatch, "A")
    assert detail["status"] == "completed" and detail["stage"] is None
    (finding,) = detail["findings"]
    assert finding["category"] in SCENARIO["A"].acceptable_categories
    assert finding["priority"] == "high" and finding["uncertainties"]

    alert = client.get(f"/api/alerts/{finding['alert_code']}").json()
    quoted = [detail["lines"][n] for n in finding["lines"]]
    assert alert["evidence"] == " … ".join(line["text"] for line in quoted)
    assert alert["start_seconds"] == quoted[0]["start_seconds"]
    assert alert["end_seconds"] == quoted[-1]["end_seconds"]
    assert alert["status"] == "pending" and alert["requires_human_review"] and alert["is_demo"]
    assert alert["analysis_engine"] == analysis.RULES_ENGINE
    assert [a["action"] for a in alert["actions"]] == ["created"]


def test_scenario_b_raises_nothing_and_says_why(sign_in, monkeypatch):
    client = sign_in("officer")
    detail = play(client, monkeypatch, "B")
    assert detail["findings"] == [] and detail["alerts"] == []
    assert "sport" in detail["analysis"]["considered"][0]["reason"]
    page = sign_in("analyst").get("/api/intelligence", params={"outcome": "clear"}).json()
    listed = next(i for i in page["items"] if i["recording_code"] == detail["code"])
    assert "kill them" in listed["considered"][0]["quote"]["text"]


def test_scenario_c_is_critical(sign_in, monkeypatch):
    (finding,) = play(sign_in("officer"), monkeypatch, "C")["findings"]
    assert (finding["category"], finding["priority"]) == ("emergency_distress", "critical")


def test_analyzing_again_does_not_duplicate_alerts(sign_in, monkeypatch):
    client = sign_in("officer")
    first = play(client, monkeypatch, "A")
    assert client.post(f"/api/recordings/{first['code']}/process").status_code == 202
    assert client.post(f"/api/recordings/{first['code']}/process").status_code == 409
    run(first["code"])
    again = client.get(f"/api/recordings/{first['code']}").json()
    assert [a["code"] for a in again["alerts"]] == [a["code"] for a in first["alerts"]]
    assert len(again["lines"]) == len(first["lines"])


def test_failure_is_reported_and_can_be_retried(sign_in, monkeypatch):
    client = sign_in("officer")

    def broken(*_):
        raise SpeechUnavailable("The speech model is not downloaded.")

    monkeypatch.setattr(speech, "transcribe", broken)
    code = upload(client).json()["code"]
    run(code)
    failed = client.get(f"/api/recordings/{code}").json()
    assert failed["status"] == "failed" and "not downloaded" in failed["error_message"]

    speak(monkeypatch, [("Good morning.", None)])
    assert client.post(f"/api/recordings/{code}/process").status_code == 202
    run(code)
    done = client.get(f"/api/recordings/{code}").json()
    assert done["status"] == "completed" and done["error_message"] is None


def test_silence_completes_without_a_transcript(sign_in, monkeypatch):
    client = sign_in("officer")
    speak(monkeypatch, [], language=None)
    code = upload(client).json()["code"]
    run(code)
    detail = client.get(f"/api/recordings/{code}").json()
    assert detail["status"] == "completed" and detail["lines"] == [] and detail["alerts"] == []


def test_a_restart_fails_half_done_work_and_requeues_the_rest(sign_in, monkeypatch):
    client = sign_in("officer")
    half_done, waiting = (upload(client).json()["code"] for _ in range(2))
    with SessionLocal() as db:
        ids = {r.code: r.id for r in db.scalars(select(Recording).where(
            Recording.code.in_([half_done, waiting])))}
        db.get(Recording, ids[half_done]).status = "processing"
        db.commit()
    requeued = []
    monkeypatch.setattr(get_settings(), "run_worker", True)
    monkeypatch.setattr(pipeline, "_worker", None)
    monkeypatch.setattr(pipeline, "_run", lambda: None)
    monkeypatch.setattr(pipeline, "submit", requeued.append)
    pipeline.start()
    assert ids[waiting] in requeued and ids[half_done] not in requeued
    failed = client.get(f"/api/recordings/{half_done}").json()
    assert failed["status"] == "failed" and "server stopped" in failed["error_message"]


def test_a_broken_model_does_not_end_the_worker(monkeypatch):
    def broken():
        raise ImportError("a library is missing")

    monkeypatch.setattr(speech, "_load", broken)
    speech.warm_up()


# --- Reading and playing ------------------------------------------------------------

def test_audio_can_be_played_from_any_point(sign_in, monkeypatch):
    client = sign_in("officer")
    code = play(client, monkeypatch, "B")["code"]
    whole = client.get(f"/api/recordings/{code}/audio")
    assert whole.status_code == 200 and whole.headers["content-type"] == "audio/wav"
    part = client.get(f"/api/recordings/{code}/audio", headers={"Range": "bytes=100-199"})
    assert part.status_code == 206 and part.content == whole.content[100:200]
    assert client.get("/api/recordings/REC-2026-0001/audio").status_code == 404


def test_seeded_transcripts_mark_their_evidence(sign_in):
    client = sign_in("officer")
    row = client.get("/api/alerts").json()["items"][-1]
    detail = client.get(f"/api/recordings/{row['recording_code']}").json()
    finding = next(f for f in detail["findings"] if f["alert_code"] == row["code"])
    assert " … ".join(detail["lines"][n]["text"] for n in finding["lines"]) == row["evidence"]
    assert not detail["has_audio"] and detail["analysis"] is None


def test_search_reads_the_transcript(sign_in, monkeypatch):
    client = sign_in("officer")
    speak(monkeypatch, [("ನಮಸ್ಕಾರ ಸರ್", "Hello, zebra crossing")], language="kn")
    code = upload(client).json()["code"]
    run(code)
    for term in ("zebra", "ನಮಸ್ಕಾರ", code):
        found = client.get("/api/recordings", params={"q": term}).json()
        assert [item["code"] for item in found["items"]] == [code], term
    assert client.get("/api/recordings", params={"q": "100%_none"}).json()["total"] == 0


# --- Development rules -----------------------------------------------------------------

def read(*texts):
    return [analysis.Line(i, i * 4.0, i * 4.0 + 3, value, None) for i, value in enumerate(texts)]


@pytest.mark.parametrize("sentence", [
    "This heat will kill me.", "The battery is dead.", "I would die for a cup of tea.",
    "They attacked the problem well.", "He is a threat with the bat.", "My phone broke.",
    "The guard was kind today.", "I need a doctor's note for the class.",
])
def test_a_single_strong_word_never_raises_a_finding(sentence):
    result, _ = rules.analyze(read("Good morning.", sentence, "See you later."), "en")
    assert result.findings == []


def test_rules_stay_quiet_on_routine_conversations():
    for conversation in demo_content.ROUTINE:
        lines = [analysis.Line(i, i, i + 1, line.text, line.translation)
                 for i, line in enumerate(conversation.lines)]
        assert rules.analyze(lines, conversation.language)[0].findings == [], conversation.title


# --- Claude engine, with the network replaced ---------------------------------------------

def answer(monkeypatch, status=200, stop_reason="end_turn", **result):
    """Run the real SDK against a canned reply and record what it sent."""
    sent = {}

    def handler(request):
        sent.update(json.loads(request.content), beta=request.headers.get("anthropic-beta"))
        if status != 200:
            return httpx2.Response(status, json={
                "type": "error", "error": {"type": "api_error", "message": "no"}})
        body = {"summary": "s", "findings": [], "considered": [], **result}
        return httpx2.Response(200, json={
            "id": "msg_test", "type": "message", "role": "assistant", "model": "claude-opus-5-6",
            "content": [] if stop_reason == "refusal" else
                       [{"type": "text", "text": json.dumps(body)}],
            "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        })

    monkeypatch.setattr(get_settings(), "ai_provider", "claude")
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "test-key")
    monkeypatch.setattr(claude, "_client", lambda: anthropic.Anthropic(
        api_key="test-key", max_retries=0, base_url="https://example.invalid",
        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)),
    ))
    return sent


def found(**changes):
    return {"category": "threatening_statement", "priority": "high", "lines": [1],
            "reasoning": "Aimed at the listener.", "uncertainties": ["Tone"], **changes}


def test_claude_request_and_answer(monkeypatch):
    sent = answer(monkeypatch, summary="Two people argue.", findings=[found()])
    outcome = analysis.analyze(read("Hello.", "Watch your back."), "en")
    assert outcome.engine == "claude-opus-5-6" and outcome.note is None
    assert outcome.result.findings[0].lines == [1]
    assert sent["model"] == "claude-opus-5-6" and sent["fallbacks"] == "default"
    assert sent["output_config"]["effort"] == "medium"
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert "server-side-fallback-2026-07-01" in sent["beta"]
    assert '"line": 1' in sent["messages"][0]["content"]


def test_findings_without_real_evidence_are_discarded(monkeypatch):
    answer(monkeypatch, findings=[found(lines=[7]), found(lines=[]), found(lines=[1, 1, 99])],
           considered=[{"lines": [50], "reason": "x"}])
    outcome = analysis.analyze(read("Hello.", "Watch your back."), "en")
    assert [f.lines for f in outcome.result.findings] == [[1]]
    assert outcome.result.considered == [] and "2 finding(s) were discarded" in outcome.note


@pytest.mark.parametrize("reply, expected", [
    ({"status": 401}, "rejected the API key"), ({"status": 429}, "rate limited"),
    ({"status": 500}, "error (500)"), ({"stop_reason": "refusal"}, "declined"),
    ({"stop_reason": "schema_enforcement_failed"}, "required format"),
    ({"findings": [found(category="bad_mood")]}, "required format"),
])
def test_a_failed_analysis_is_never_replaced_by_the_rules(monkeypatch, reply, expected):
    answer(monkeypatch, **reply)
    outcome = analysis.analyze(read("Hello."), "en")
    assert outcome.status == "failed" and expected in outcome.note
    assert outcome.result.findings == [] and outcome.engine != analysis.RULES_ENGINE


# --- Database upgrade ------------------------------------------------------------------------

def test_an_older_database_gets_the_new_columns():
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE recordings DROP COLUMN notice"))
    create_schema()
    assert "notice" in {column["name"] for column in inspect(engine).get_columns("recordings")}


def test_scenario_audio_files_exist():
    folder = Path(__file__).resolve().parents[2] / "demo_audio"
    for scenario in SCENARIOS:
        assert (folder / scenario.filename).is_file()
