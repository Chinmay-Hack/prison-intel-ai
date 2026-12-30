"""Indirect talk: signs, doubts about wording, history of an assessment, review status, earlier calls."""

from datetime import timedelta

import pytest
from conftest import station
from sqlalchemy import select
from test_live import advance, begin, claude_says, play_through, quiet, session  # noqa: F401
from test_local_ai import passage, qwen
from test_recordings import found
from test_reviews import NOTE, new_alert, step

from app.db import SessionLocal, utcnow
from app.models import (
    Alert, AuditLog, ConversationAnalysis, Recording, RecordingSource, RecordingStatus, Telephone,
    TranscriptSegment,
)
from app.services import analysis
from app.services.analysis import ollama
from app.services.analysis.schema import Line

FOUR = ["One.", "Two.", "Three.", "Four."]


def detail(client, code):
    reply = client.get(f"/api/alerts/{code}")
    assert reply.status_code == 200, reply.text
    return reply.json()


def read(*texts):
    return [Line(i, i * 4.0, i * 4.0 + 3, text, None) for i, text in enumerate(texts)]


# --- What the model says about indirect talk ------------------------------------------------

def test_signs_and_doubts_about_the_wording_reach_the_finding(monkeypatch):
    qwen(monkeypatch, [passage("ಸ್ವೀಟ್ ಕಳಿಸು", 1, category="prohibited_activity", wording="not_sure",
                               signs=["indirect_reference", "indirect_reference", "coordination"])])
    (finding,) = analysis.analyze(read("ಹೇಗಿದ್ದೀಯಾ", "ಸ್ವೀಟ್ ಕಳಿಸು"), "kn").result.findings
    assert finding.signs == ["indirect_reference", "coordination"]
    assert finding.uncertainties == [ollama.NOT_UNDERSTOOD, "Who is meant is unknown."]


def test_an_unknown_sign_is_refused(monkeypatch):
    qwen(monkeypatch, [passage("Two.", 1, signs=["guilty"])])
    assert analysis.analyze(read("One.", "Two."), "en").status == "failed"


def test_an_unclear_passage_keeps_its_signs_and_raises_nothing(monkeypatch):
    qwen(monkeypatch, [passage("Two.", 1, verdict="unclear", signs=["repeated_reference"])])
    result = analysis.analyze(read("One.", "Two."), "en").result
    assert not result.findings and result.unclear[0].signs == ["repeated_reference"]


# --- How an assessment changes during a call ------------------------------------------------

def test_the_history_shows_the_way_from_a_doubt_to_an_alert(sign_in, monkeypatch):
    client = sign_in("officer")
    claude_says(
        monkeypatch,
        {"unclear": [{"category": "prohibited_activity", "lines": [1], "reason": "May be real sweets."}]},
        {"findings": [found(category="prohibited_activity", lines=[0, 1], priority="medium",
                            signs=["contradiction"])]},
        {"findings": [found(category="prohibited_activity", lines=[0, 1], priority="medium",
                            signs=["contradiction"], reasoning="The same in other words.")]},
        {"findings": [found(category="prohibited_activity", lines=[0, 1], priority="high",
                            signs=["contradiction", "coordination"])]},
    )
    monitor, _ = begin(client, monkeypatch, [*FOUR, "Five.", "Six.", "Seven.", "Eight."])
    advance(monitor, 8.5)
    assert not session(client, monitor.code)["alerts"]
    play_through(monitor)
    (raised,) = session(client, monitor.code)["alerts"]
    steps = detail(client, raised["alert_code"])["assessments"]
    assert [s["outcome"] for s in steps] == ["unclear", "concern", "concern"]
    assert steps[0]["explanation"] == "May be real sweets."
    assert [s["priority"] for s in steps] == [None, "medium", "high"]
    assert steps[-1]["signs"] == ["contradiction", "coordination"]
    heard = [s["heard_seconds"] for s in steps]
    assert heard == sorted(heard)


def test_a_later_reading_of_an_alert_under_review_is_only_recorded(sign_in, monkeypatch):
    client = sign_in("officer")
    claude_says(monkeypatch, {"findings": [found(lines=[1], priority="medium")]},
                {"findings": [found(lines=[0, 1], priority="critical", continues=1)]})
    monitor, _ = begin(client, monkeypatch, FOUR)
    advance(monitor, 8.5)
    code = session(client, monitor.code)["alerts"][0]["alert_code"]
    client.post(f"/api/alerts/{code}/remarks", json={"body": "Listening now."})
    play_through(monitor)
    alert = detail(client, code)
    assert alert["priority"] == "medium"  # untouched
    assert [s["priority"] for s in alert["assessments"]] == ["medium", "critical"]


@pytest.mark.parametrize("later, outcome", [
    ({"considered": [{"lines": [1], "reason": "They rehearse a play."}]}, "harmless"), ({}, "not_mentioned"),
])
def test_a_withdrawn_concern_stays_visible(sign_in, monkeypatch, later, outcome):
    client = sign_in("officer")
    claude_says(monkeypatch, {"findings": [found(lines=[1])]}, later)
    monitor, _ = begin(client, monkeypatch, FOUR)
    advance(monitor, 8.5)
    play_through(monitor)
    alert = detail(client, session(client, monitor.code)["alerts"][0]["alert_code"])
    assert alert["status"] == "pending" and alert["review_status"] == "requires_review"
    assert [s["outcome"] for s in alert["assessments"]] == ["concern", outcome]


def test_a_failed_reading_changes_no_assessment(sign_in, monkeypatch):
    client = sign_in("officer")
    claude_says(monkeypatch, {"findings": [found(lines=[1])]}, 529)
    monitor, _ = begin(client, monkeypatch, FOUR)
    advance(monitor, 8.5)
    play_through(monitor)
    code = session(client, monitor.code)["alerts"][0]["alert_code"]
    assert [s["outcome"] for s in detail(client, code)["assessments"]] == ["concern"]
    with SessionLocal() as db:  # as after the retention policy: the words are gone, the step stays
        number = db.scalar(select(Alert.recording_id).where(Alert.code == code))
        for run in db.scalars(select(ConversationAnalysis).where(ConversationAnalysis.recording_id == number)):
            db.delete(run)
        db.commit()
    (kept,) = detail(client, code)["assessments"]
    assert kept["outcome"] == "concern" and kept["explanation"] is None


# --- Review status --------------------------------------------------------------------------

@pytest.mark.parametrize("verdict, status", [
    ("confirmed", "officer_verified"), ("not_confirmed", "not_substantiated"), ("unclear", "requires_review"),
])
def test_only_a_finding_of_an_officer_changes_the_review_status(sign_in, verdict, status):
    client, code = sign_in("officer"), new_alert()
    assert detail(client, code)["review_status"] == "requires_review"
    step(client, code, "acknowledge")
    assert detail(client, code)["review_status"] == "requires_review"
    step(client, code, "finding", verdict=verdict, note=NOTE)
    assert detail(client, code)["review_status"] == status


# --- Earlier calls of the same telephone ----------------------------------------------------

def call(phone: str, days: int, *texts, alert_lines=None) -> str:
    with SessionLocal() as db:
        telephone = db.scalar(select(Telephone).where(Telephone.code == phone))
        when, number = utcnow() - timedelta(days=days), f"{phone}-{days}"
        recording = Recording(
            code=f"REC-{number}", title="Call", source=RecordingSource.UPLOAD, recorded_at=when,
            status=RecordingStatus.COMPLETED, created_at=when, telephone_id=telephone.id,
            facility_id=telephone.facility_id)
        db.add(recording)
        db.flush()
        for i, text in enumerate(texts):
            db.add(TranscriptSegment(recording_id=recording.id, position=i, start_seconds=i * 4,
                                     end_seconds=i * 4 + 3, text=text))
        if alert_lines:
            db.add(Alert(
                code=f"ALT-{number}", recording_id=recording.id, category="prohibited_activity",
                priority="high", evidence=" … ".join(texts[i] for i in alert_lines),
                evidence_lines=alert_lines, start_seconds=0, end_seconds=9, reasoning="r",
                analysis_engine="test"))
        db.commit()
    return f"ALT-{number}"


def test_the_same_expressions_are_found_only_on_the_same_telephone(sign_in):
    phone, other = station(), station()
    call(phone, 9, "ನಮಸ್ಕಾರ ಅಮ್ಮಾ", "ನೀಲಿ ಡಬ್ಬದ ಮಾವಿನಹಣ್ಣು ಬಂತಾ")
    call(phone, 8, "ನಮಸ್ಕಾರ ಅಮ್ಮಾ", "ಮಳೆ ಜೋರಾಗಿದೆ")
    call(other, 7, "ನೀಲಿ ಡಬ್ಬದ ಮಾವಿನಹಣ್ಣು ಬಂತಾ")
    code = call(phone, 1, "ನಮಸ್ಕಾರ ಅಮ್ಮಾ", "ಡಬ್ಬದಲ್ಲಿ ಮಾವಿನಹಣ್ಣಿಗೆ ಎಂಟು ಸಾವಿರ", alert_lines=[1])
    client = sign_in("officer")
    reply = client.get(f"/api/alerts/{code}/earlier-calls")
    assert reply.status_code == 200, reply.text
    body = reply.json()
    assert body["calls_compared"] == 2 and body["telephone"]["code"] == phone
    (echo,) = body["echoes"]
    assert echo["recording_code"] == f"REC-{phone}-9"
    assert echo["lines"][0]["text"] == "ನೀಲಿ ಡಬ್ಬದ ಮಾವಿನಹಣ್ಣು ಬಂತಾ" and len(echo["words"]) == 2
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog).where(
            AuditLog.action == "alert.earlier_calls_viewed", AuditLog.entity_id == code))


def test_greetings_and_later_calls_do_not_count(sign_in):
    phone = station()
    for day in (9, 8, 7, 6):
        call(phone, day, "ನಮಸ್ಕಾರ ಅಮ್ಮಾ ಹೇಗಿದ್ದೀರಾ")
    code = call(phone, 5, "ನಮಸ್ಕಾರ ಅಮ್ಮಾ ಹೇಗಿದ್ದೀರಾ ಡಬ್ಬದಲ್ಲಿ", alert_lines=[0])
    call(phone, 1, "ನಮಸ್ಕಾರ ಡಬ್ಬದಲ್ಲಿ ಅಮ್ಮಾ")
    body = sign_in("officer").get(f"/api/alerts/{code}/earlier-calls").json()
    assert body["echoes"] == [] and body["calls_compared"] == 4


def test_roles_without_conversations_cannot_compare_calls(sign_in):
    code = call(station(), 1, "ಡಬ್ಬದಲ್ಲಿ ಮಾವಿನಹಣ್ಣಿಗೆ", alert_lines=[0])
    assert sign_in("admin").get(f"/api/alerts/{code}/earlier-calls").status_code == 403


@pytest.mark.parametrize("category, alerts", [("prohibited_activity", 0), ("emergency_distress", 1)])
def test_a_passage_with_an_ordinary_explanation_stays_an_observation(monkeypatch, category, alerts):
    """Except when somebody may need help: that always reaches an officer as an alert."""
    from test_local_ai import checked
    qwen(monkeypatch, [passage("Two.", 1, category=category, signs=["indirect_reference"])],
         checked(fits="yes", category=category))
    result = analysis.analyze(read("One.", "Two."), "en").result
    assert len(result.findings) == alerts and len(result.unclear) == 1 - alerts
    if not alerts:
        assert "They meet a friend." in result.unclear[0].reason
        assert result.unclear[0].signs == ["indirect_reference"]
