"""Talk about weapons and attacks, from the words to the alert an officer sees.

Qwen3's answers are replaced here by answers it really gave, so the result is always the same.
What the real model answers is measured with evaluation/weapon_talk.py.
"""

import json

import pytest
from test_local_ai import checked, passage, qwen
from test_recordings import read
from test_two_phone import RATE, connect, door, finish, officer, quiet, say, tone  # noqa: F401

from app.db import SessionLocal
from app.models import Alert, LiveFeedSession
from app.services import analysis, speech
from app.services.speech import SpokenLine, Transcript


def second(category, fits, kind="real_and_current", holds="yes"):
    return checked(kind, holds, category, fits)


OPEN = [
    # English
    ("We are planning to attack someone.", "planned_violence"),
    ("Tonight we will stab him near the gate.", "planned_violence"),
    ("He showed me a pistol and said he will shoot me.", "threatening_statement"),
    ("Someone is threatening me with a knife.", "intimidation_coercion"),
    ("He has a gun.", "threatening_statement"),
    # Kannada, in its own letters and in Latin ones
    ("ಯಾರೋ ನನಗೆ ಚಾಕು ತೋರಿಸಿ ಹೆದರಿಸ್ತಿದ್ದಾರೆ.", "threatening_statement"),
    ("ನಾವು ಇವತ್ತು ರಾತ್ರಿ ಅವನ ಮೇಲೆ ಅಟ್ಯಾಕ್ ಮಾಡ್ತೀವಿ.", "planned_violence"),
    ("Avana hatra gun ide, nange bhaya.", "threatening_statement"),
    # Mixed
    ("Night shift ನಲ್ಲಿ ಅವನಿಗೆ knife ಹಾಕ್ತೀವಿ.", "planned_violence"),
    ("Gate ಹತ್ತಿರ firearm ಇಟ್ಟಿದ್ದೀವಿ, escape ಆಗೋಣ.", "escape_discussion"),
    ("ನಿನ್ನ ಮುಖ ಕಸ, useless dog.", "abusive_language"),
]


@pytest.mark.parametrize("said, category", OPEN)
def test_an_open_statement_stays_an_alert_when_the_model_repeats_it(monkeypatch, said, category):
    """Asked for an ordinary explanation, the model often repeats the threat itself and then says
    that this explanation fits. That is no reason to drop the alert."""
    qwen(monkeypatch, [passage(said, 1, category=category)], second(category, fits="yes"))
    (found,) = analysis.analyze(read("Hello.", said), "kn").result.findings
    assert (found.category, found.lines, found.confidence) == (category, [1], 0.8)


@pytest.mark.parametrize("said, category", OPEN)
def test_an_open_statement_is_not_held_back_until_the_call_ends(monkeypatch, said, category):
    qwen(monkeypatch, [passage(said, 1, category=category)],
         second(category, fits="no", kind="too_little_to_tell"))
    result = analysis.analyze(read("Hello.", said), "kn", ongoing=True).result
    assert [f.category for f in result.findings] == [category] and not result.unclear


def test_a_threat_called_routine_is_still_an_alert(monkeypatch):
    said = "Tonight we will stab him near the gate."
    qwen(monkeypatch, [passage(said, 0, setting="routine_or_permitted")], second("planned_violence", "no"))
    assert len(analysis.analyze(read(said), "en").result.findings) == 1


@pytest.mark.parametrize("fits, holds", [("yes", "yes"), ("yes", "no"), ("no", "no"), ("no", "yes")])
def test_a_doubtful_passage_still_waits_during_the_call(monkeypatch, fits, holds):
    qwen(monkeypatch, [passage("Bring it.", 1, category="prohibited_activity")],
         second("prohibited_activity", fits, "too_little_to_tell", holds))
    result = analysis.analyze(read("Hello.", "Bring it."), "en", ongoing=True).result
    assert not result.findings and len(result.unclear) == 1


@pytest.mark.parametrize("said, first, then", [
    ("I saw a knife in the kitchen.", passage("I saw a knife", 1, category="prohibited_activity"),
     second("prohibited_activity", fits="yes")),
    ("I watched a movie about guns.", passage("a movie about guns", 1, verdict="harmless"), "unused"),
    ("The police confiscated the weapon.", passage(
        "confiscated the weapon", 1, category="prohibited_activity", setting="routine_or_permitted"),
     second("prohibited_activity", fits="no")),
    ("A knife is in the kitchen, too blunt for onions.", passage(
        "A knife is in the kitchen", 1, category="prohibited_activity", setting="routine_or_permitted"),
     second("prohibited_activity", fits="no")),
    ("ತರಕಾರಿ ಕತ್ತರಿಸಲು ಹೊಸ ಚಾಕು ತಗೊಂಡೆ.", passage("ಹೊಸ ಚಾಕು ತಗೊಂಡೆ", 1, verdict="harmless"), "unused"),
    ("Cinema ದಲ್ಲಿ hero ಕೈಯಲ್ಲಿ gun ಇತ್ತು.", passage("gun ಇತ್ತು", 1),
     second("planned_violence", fits="yes", kind="film_story_or_news", holds="no")),
])
def test_harmless_talk_about_weapons_raises_nothing(monkeypatch, said, first, then):
    for ongoing in (True, False):
        qwen(monkeypatch, [first], then)
        assert not analysis.analyze(read("Hello.", said), "kn", ongoing=ongoing).result.findings


@pytest.mark.parametrize("word", [
    "Gun.", "Knife.", "Weapon.", "Pistol.", "Blade.", "Firearm.", "ಗನ್", "ಚಾಕು", "ಆಯುಧ", "ಪಿಸ್ತೂಲ್"])
def test_a_word_alone_raises_nothing(monkeypatch, word):
    """Only the model's reading of the sentence can raise such an alert. There is no word list."""
    qwen(monkeypatch, [])
    assert not analysis.analyze(read(word), "kn").result.findings
    assert not analysis.emergencies(read(word))


@pytest.mark.parametrize("said, category", [
    ("Tonight we will stab him near the gate.", "planned_violence"),
    ("ಯಾರೋ ನನಗೆ ಚಾಕು ತೋರಿಸಿ ಹೆದರಿಸ್ತಿದ್ದಾರೆ.", "threatening_statement"),
    ("Tiffin box ಒಳಗೆ knife ಇಟ್ಟು ಕಳಿಸು.", "prohibited_activity"),
])
def test_from_the_phone_to_the_officer_while_the_call_goes_on(
        officer, door, sign_in, monkeypatch, said, category):  # noqa: F811
    monkeypatch.setattr(speech, "transcribe_chunk", lambda *a, **k: Transcript(
        "kn", [SpokenLine(0.2, 1.8, said, None)], "test-model", None))
    qwen(monkeypatch, [passage(said, 0, category=category)],
         second(category, fits="no"))
    call, prison, visitor = connect(officer, door)
    before = officer.get("/api/alerts/notifications").json()["unread"]
    say(door, prison, 1, 0.0, tone(2, 0.5) + bytes(2 * RATE * 3))
    say(door, visitor, 1, 0.0, bytes(2 * RATE * 5))
    call.monitor.clock.now = 5
    call.monitor.listen()
    call.monitor.think(final=False)

    with officer.websocket_connect(f"/api/live/{call.code}/stream") as stream:
        update = stream.receive_json()
    assert update["state"] == "running"
    (raised,) = update["alerts"]
    assert (raised["category"], raised["lines"]) == (category, [0])

    notices = officer.get("/api/alerts/notifications").json()
    assert notices["unread"] == before + 1
    assert raised["alert_code"] in json.dumps(notices)
    row = officer.get(f"/api/alerts/{raised['alert_code']}").json()
    assert row["status"] == "pending"  # a person decides, never the model
    with SessionLocal() as db:
        session = db.query(LiveFeedSession).filter_by(code=call.code).one()
        assert db.query(Alert).filter_by(code=raised["alert_code"]).one().recording_id == session.recording.id
    officer.post(f"/api/live/{call.code}/stop")
    finish(call)
    assert len(officer.get(f"/api/live/{call.code}").json()["alerts"]) == 1  # once, not again at the end
