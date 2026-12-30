"""Two people on one call: channels, sides, languages, facilities, load and what happens on failure.

As in test_live, a stand-in hears only the script that lies in the audio it is given. The loudness
tells the moment in the call, and its sign tells the channel: above zero is channel 1.
"""

import io
import wave

import numpy as np
import pytest
from conftest import station
from sqlalchemy import select, text, update
from sqlalchemy.exc import OperationalError
from test_live import StillClock, advance, play_through, quiet, session  # noqa: F401
from test_recordings import upload

from app import migrations
from app.core.config import get_settings
from app.db import SessionLocal
from app.models import (
    AudioSegment, AuditLog, Facility, Recording, SchemaMigration, Side, SpeakerChannel, Telephone,
)
from app.services import analysis, calls, gpu, languages, live, load, pipeline, speakers, speech
from app.services.speech import SpokenLine, Transcript

RATE = 16_000
# side, start, end, text
CALL = (
    ("P", 0.5, 3.0, "Did you tell the officer about the money?"),
    ("V", 3.6, 6.0, "I told him what I saw."),
    ("P", 6.6, 11.5, "If you speak to him again, you will not walk out of that workshop."),
    ("V", 12.0, 13.5, "Are you threatening me?"),
    ("P", 14.2, 17.0, "I am telling you what happens."),
)
LENGTH = 19.0


def two_channels(seconds=LENGTH, same=False) -> bytes:
    count, out = int(RATE * seconds), io.BytesIO()
    ramp = np.linspace(400, 32_000, count).astype("<i2")
    with wave.open(out, "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(np.column_stack([ramp, ramp if same else -ramp]).tobytes())
    return out.getvalue()


def one_channel(sign, seconds=LENGTH) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes((sign * np.linspace(400, 32_000, int(RATE * seconds))).astype("<i2").tobytes())
    return out.getvalue()


@pytest.fixture
def ears(monkeypatch):
    """Hears channel 1 as P and channel 2 as V. Returns what was asked for."""
    asked = []

    def lines_in(samples):
        side = "P" if samples[0] > 0 else "V"
        start = (abs(float(samples[0])) * 32768 - 400) / 31_600 * LENGTH
        return side, start, start + samples.size / RATE

    def transcribe(samples, language, earlier):
        side, start, end = lines_in(samples)
        asked.append((side, round(start, 1), language, earlier))
        found = []
        for who, first, last, said in CALL:
            a, b = max(first, start), min(last, end)
            if who == side and b - a > 0.1:
                words, whole = said.split(), last - first
                part = words[round(len(words) * (a - first) / whole):round(len(words) * (b - first) / whole)]
                if part:
                    found.append(SpokenLine(round(a - start, 2), round(b - start, 2), " ".join(part), None))
        return Transcript(language or "en", found, "test-model", None)

    def has_speech(samples):
        side, start, end = lines_in(samples)
        return any(who == side and min(b, end) - max(a, start) > 0.1 for who, a, b, _ in CALL)

    monkeypatch.setattr(speech, "transcribe_chunk", transcribe)
    monkeypatch.setattr(speech, "has_speech", has_speech)
    return asked


def start(client, audio=None, layout="prison_first", phone=None, **more):
    source = upload(client, audio or two_channels(), channel_layout=layout).json()["code"]
    reply = client.post("/api/live", json={
        "telephone_code": phone or station(), "recording_code": source, **more})
    assert reply.status_code == 201, reply.text
    monitor = live.find(reply.json()["code"])
    monitor.clock = StillClock(monitor.clock.duration)
    return monitor


# --- Separate channels -------------------------------------------------------------------------------

def test_two_channels_become_one_conversation_in_spoken_order(sign_in, ears):
    client = sign_in("officer")
    monitor = start(client)
    seen = []
    while advance(monitor, 4.0):
        shown = session(client, monitor.code)
        now = shown["lines"]
        assert now[:len(seen)] == seen  # a line never moves or changes once it is shown
        for draft in shown["drafts"]:  # and it is not shown a second time as a draft
            assert not any(line["text"] in draft["text"] for line in now
                           if line["speaker"] == draft["side"])
        seen = now
    done = session(client, monitor.code)
    assert [(line["speaker"], line["text"]) for line in done["lines"]] == [
        ({"P": "prison", "V": "visitor"}[who], said) for who, _, _, said in CALL]
    assert [line["position"] for line in done["lines"]] == list(range(len(CALL)))
    for line, (_, first, last, _) in zip(done["lines"], CALL, strict=True):
        assert line["start_seconds"] == pytest.approx(first, abs=0.05)
        assert line["end_seconds"] == pytest.approx(last, abs=0.05)
    assert [(c["side"], c["attribution"]) for c in done["channels"]] == [
        ("prison", "source_channel"), ("visitor", "source_channel")]
    assert all(len(c["waveform"]) == 800 for c in done["channels"])
    assert done["state"] == "ended" and done["drafts"] == []


def test_the_source_decides_which_side_is_which(sign_in, ears):
    """Never the first voice: here the outside caller is on channel 1 and speaks first."""
    client = sign_in("officer")
    monitor = start(client, layout="visitor_first")
    play_through(monitor)
    lines = session(client, monitor.code)["lines"]
    assert [line["speaker"] for line in lines] == ["visitor", "prison", "visitor", "prison", "visitor"]


def test_each_side_gets_only_its_own_words_as_help(sign_in, ears):
    monitor = start(sign_in("officer"))
    play_through(monitor)
    own = {side: " ".join(said for who, _, _, said in CALL if who == side) for side in "PV"}
    for side, _, _, earlier in ears:
        assert earlier in own[side]


def test_the_analysis_reads_both_sides_and_an_alert_names_the_side(sign_in, ears):
    client = sign_in("officer")
    monitor = start(client)
    play_through(monitor)
    assert [line.speaker for line in monitor.lines] == ["prison", "visitor"] * 2 + ["prison"]
    (alert, *_) = session(client, monitor.code)["alerts"]
    assert alert["speakers"] == ["prison"] and 2 in alert["lines"]
    shown = client.get(f"/api/alerts/{alert['alert_code']}").json()
    assert shown["speakers"] == ["prison"] and shown["session_code"] == monitor.code
    assert shown["telephone"]["code"].startswith("TEST-")


def test_all_audio_of_both_sides_is_accounted_for(sign_in, ears):
    client = sign_in("officer")
    monitor = start(client)
    play_through(monitor)
    with SessionLocal() as db:
        for channel in (0, 1):
            pieces = db.scalars(
                select(AudioSegment).where(AudioSegment.recording_id == monitor.recording_id,
                                           AudioSegment.channel == channel).order_by(AudioSegment.id)
            ).all()
            assert pieces[0].start_seconds == 0
            assert pieces[-1].end_seconds == pytest.approx(LENGTH, abs=0.05)
            for before, after in zip(pieces, pieces[1:]):
                assert after.start_seconds == before.end_seconds
            assert sum(p.lines for p in pieces) == sum(who == "PV"[channel] for who, *_ in CALL)


def test_two_recordings_make_one_call(sign_in, ears):
    client = sign_in("officer")
    visitor = upload(client, one_channel(-1)).json()["code"]
    prison = upload(client, one_channel(1)).json()["code"]
    same = {"telephone_code": station(), "recording_code": prison}
    assert client.post("/api/live", json={**same, "visitor_recording_code": prison}).status_code == 422
    assert client.post("/api/live", json={**same, "visitor_recording_code": "NO"}).status_code == 404
    reply = client.post("/api/live", json={**same, "visitor_recording_code": visitor})
    assert reply.status_code == 201, reply.text
    monitor = live.find(reply.json()["code"])
    monitor.clock = StillClock(monitor.clock.duration)
    play_through(monitor)
    assert [line["speaker"] for line in session(client, monitor.code)["lines"]] == [
        "prison", "visitor", "prison", "visitor", "prison"]
    with SessionLocal() as db:
        entry = db.scalar(select(AuditLog).where(
            AuditLog.entity_id == monitor.code, AuditLog.action == "live.started"))
    assert prison in entry.detail["source"] and visitor in entry.detail["source"]


def test_lines_that_wait_for_the_other_side_survive_a_failure(sign_in, ears, monkeypatch):
    client = sign_in("officer")
    monitor = start(client)
    monitor.clock.now = 5.0
    monitor.listen()
    inner = speech.transcribe_chunk
    monkeypatch.setattr(speech, "transcribe_chunk", lambda samples, *rest: (
        inner(samples, *rest) if samples[0] > 0 else (_ for _ in ()).throw(
            speech.SpeechUnavailable("The speech model stopped."))))
    monitor.clock.now = 13.4
    with pytest.raises(speech.SpeechUnavailable):
        monitor.listen()
    assert any(channel.held for channel in monitor.channels)
    monitor.fail("The speech model stopped.")
    done = session(client, monitor.code)
    assert done["state"] == "failed"
    assert CALL[2][3] in [line["text"] for line in done["lines"]]


def test_a_database_failure_ends_the_call_and_is_told(sign_in, ears, monkeypatch):
    client = sign_in("officer")
    monitor = start(client)

    def broken(*_):
        raise OperationalError("insert", {}, Exception("the database went away"))

    monkeypatch.setattr(calls, "segment", broken)
    monitor.clock.now = LENGTH
    monitor._keep_listening()
    done = session(client, monitor.code)
    assert done["state"] == "failed" and "could not be stored" in done["error_message"]


# --- One channel -------------------------------------------------------------------------------------

def test_an_undeclared_stereo_file_is_not_guessed(sign_in, ears):
    client = sign_in("officer")
    monitor = start(client, audio=one_channel(1), layout="")
    play_through(monitor)
    done = session(client, monitor.code)
    assert {line["speaker"] for line in done["lines"]} == {"unknown"}
    assert [(c["side"], c["attribution"]) for c in done["channels"]] == [("unknown", "none")]


@pytest.mark.parametrize("audio, words", [
    (two_channels(same=True), "same sound"), (one_channel(1), "only one"),
])
def test_a_false_declaration_is_noticed(sign_in, ears, audio, words):
    client = sign_in("officer")
    monitor = start(client, audio=audio)
    assert len(monitor.channels) == 1
    play_through(monitor)
    done = session(client, monitor.code)
    assert words in done["notice"] and {line["speaker"] for line in done["lines"]} == {"unknown"}


def test_a_line_goes_to_the_voice_that_clearly_speaks():
    one, two = Side.SPEAKER_1, Side.SPEAKER_2
    turns = [speakers.Turn(0, 3, one), speakers.Turn(3, 6, two), speakers.Turn(5, 8, one)]
    assert speakers.side_of(0.5, 2.5, turns) == one
    assert speakers.side_of(2.8, 5.0, turns) == two
    assert speakers.side_of(5.0, 6.0, turns) == Side.UNKNOWN  # both at once
    assert speakers.side_of(9, 10, turns) == Side.UNKNOWN  # nobody


def test_a_line_is_cut_where_the_voice_changes_without_losing_a_word():
    words = tuple((i * 0.5, i * 0.5 + 0.4, f" w{i}") for i in range(12))
    line = SpokenLine(0, 5.9, "".join(w[2] for w in words).strip(), None, words=words)
    turns = [speakers.Turn(0, 3, Side.SPEAKER_1), speakers.Turn(3, 6, Side.SPEAKER_2)]
    pieces = calls.by_voice(line, turns)
    assert [side for _, side in pieces] == [Side.SPEAKER_1, Side.SPEAKER_2]
    assert " ".join(piece.text for piece, _ in pieces) == line.text


def test_voices_are_compared_only_within_a_call():
    separator, other = speakers.Separator(), speakers.Separator()
    a, b, c = np.eye(3)
    assert separator._match({0: (a, 5.0), 1: (b, 3.0)}) == {0: Side.SPEAKER_1, 1: Side.SPEAKER_2}
    assert separator._match({7: (b, 4.0)}) == {7: Side.SPEAKER_2}
    assert separator._match({3: (c, 4.0)}) == {}  # a third voice is nobody's
    assert other._match({0: (b, 4.0)}) == {}  # one voice alone is not told apart from anything
    assert other._match({0: (b, 4.0), 1: (a, 2.0)}) == {  # another call starts again
        0: Side.SPEAKER_1, 1: Side.SPEAKER_2}


def test_a_broken_separation_keeps_the_words(sign_in, ears, monkeypatch):
    client = sign_in("officer")
    monkeypatch.setattr(speakers, "is_available", lambda: True)
    monkeypatch.setattr(speakers, "_load", lambda: 1 / 0)
    monitor = start(client, audio=one_channel(1), layout="mixed")
    assert session(client, monitor.code)["channels"][0]["attribution"] == "voice_separation"
    play_through(monitor)
    done = session(client, monitor.code)
    assert [line["text"] for line in done["lines"]] == [said for who, _, _, said in CALL if who == "P"]
    assert "could not be told apart" in done["notice"]


def test_an_upload_keeps_its_two_sides(sign_in, monkeypatch):
    client = sign_in("officer")
    monkeypatch.setattr(speech, "has_speech", lambda samples: True)
    monkeypatch.setattr(speech, "transcribe", lambda samples, language, progress: Transcript(
        "en", [SpokenLine(a, b, said, None, language="en") for who, a, b, said in CALL
               if who == ("P" if samples[0] > 0 else "V")], "test-model", None))
    code = upload(client, two_channels(), channel_layout="prison_first").json()["code"]
    with SessionLocal() as db:
        number = db.scalar(select(Recording.id).where(Recording.code == code))
    pipeline.process(number)
    done = client.get(f"/api/recordings/{code}").json()
    assert done["status"] == "completed", done["error_message"]
    assert [line["speaker"] for line in done["lines"]] == [
        "prison", "visitor", "prison", "visitor", "prison"]
    assert done["findings"][0]["speakers"] == ["prison"]


# --- Languages ---------------------------------------------------------------------------------------

def test_languages_are_read_from_the_letters():
    assert languages.written_in("ನಾಳೆ court ಗೆ ಬಾ") == ["kn", "en"]
    assert languages.written_in("घर चलो") == ["hi"] and languages.written_in("123") == []


def test_every_line_keeps_its_own_language(sign_in, monkeypatch):
    client = sign_in("officer")
    said = [SpokenLine(0.5, 2, "ನಮಸ್ಕಾರ", "Hello", language="kn"),
            SpokenLine(3, 4, "Call the lawyer.", None, language="en"),
            SpokenLine(5, 7, "ठीक है", "All right", language="hi")]
    asked = []

    def transcribe(samples, language, _):
        asked.append(language)
        return Transcript("kn", said if len(asked) == 1 else [], "test-model", None)

    monkeypatch.setattr(speech, "transcribe_chunk", transcribe)
    monitor = start(client, audio=one_channel(1), layout="")
    monitor.clock.now = 10.0
    monitor.listen()
    now = session(client, monitor.code)
    assert [line["language"] for line in now["lines"]] == ["kn", "en", "hi"]
    assert set(now["languages"]) == {"kn", "en", "hi"}
    monitor.clock.now = LENGTH
    monitor.listen()
    assert set(asked) == {None}  # never forced into the language heard first
    monitor.finish()
    # Played again, the call is still not forced into one language.
    with SessionLocal() as db:
        again = live.from_recording(db.get(Recording, monitor.recording_id))
        assert again.language is None


def test_a_kannada_model_hears_only_the_kannada(monkeypatch):
    """Optional and off by default. English stays with the main model."""
    from types import SimpleNamespace as Made

    from app.core.config import get_settings

    assert get_settings().kannada_speech_model == ""
    monkeypatch.setattr(speech, "_translate", lambda *_: "in English")
    heard = []

    def model(name):
        def transcribe(samples, language, clip_timestamps=None, **_):
            heard.append((name, language))
            start, end = (clip_timestamps or [0.0, samples.size / RATE])[:2]
            return iter([Made(start=start, end=end, text=f"{name} text", words=[],
                              avg_logprob=-0.1)]), None
        return Made(transcribe=transcribe)

    monkeypatch.setattr(speech, "_load", lambda: speech._Loaded(model("main"), "GPU"))
    monkeypatch.setattr(speech, "_kannada_model", lambda: model("kannada"))
    monkeypatch.setattr(speech, "_within", lambda samples, spans: spans)
    monkeypatch.setattr(speech, "_stretches", lambda *_: [
        (0.0, 3.0, "kn", True), (4.0, 7.0, "en", True)])
    found = speech.transcribe_chunk(np.zeros(RATE * 8, np.float32), None, "")
    assert heard == [("kannada", "kn"), ("main", "en")]
    assert [(l.start, l.end, l.language, l.translation) for l in found.lines] == [
        (0.0, 3.0, "kn", "in English"), (4.0, 7.0, "en", None)]
    assert "Kannada by" in found.model


def test_a_missing_kannada_model_is_told(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "kannada_speech_model", "not-there")
    monkeypatch.setattr(speech, "_kannada", None)
    with pytest.raises(speech.SpeechUnavailable, match="not-there is not in the models folder"):
        speech._kannada_model()


def test_stretches_choose_a_language_and_short_ones_follow(monkeypatch):
    import faster_whisper.vad

    spans = [(0, 3), (4, 4.5), (6, 9)]
    monkeypatch.setattr(faster_whisper.vad, "get_speech_timestamps", lambda *_: [
        {"start": int(a * RATE), "end": int(b * RATE)} for a, b in spans])

    class Model:
        shares = iter([{"kn": 0.9, "en": 0.05}, {"en": 0.5, "kn": 0.4}, {"en": 0.8, "kn": 0.1}])

        def detect_language(self, _):
            found = {"hi": 0.0, **next(self.shares)}
            return None, None, list(found.items())

    found = speech._stretches(Model(), np.zeros(RATE * 10, np.float32))
    assert [code for _, _, code, _ in found] == ["kn", "en", "en"] or [
        code for _, _, code, _ in found] == ["kn", "kn", "en"]
    assert [code for code, _ in speech._grouped(found)] == ["kn", "en"]


# --- Facilities and stations -------------------------------------------------------------------------

def test_facilities_and_numbers_are_dynamic(sign_in):
    client = sign_in("admin")
    made = client.post("/api/facilities", json={"name": "Fictional Jail West", "place": "Hubballi", "is_demo": True})
    assert made.status_code == 201 and made.json()["code"].startswith("FAC-")
    assert client.post("/api/facilities", json={"name": "fictional jail WEST", "is_demo": True}).status_code == 409
    entry = {"name": "Library phone", "prison": "Fictional jail west", "block": "C", "station_number": "1",
             "is_demo": True}
    expected = client.get("/api/telephones/next-code").json()["code"]
    first = client.post("/api/telephones", json=entry).json()
    many = client.post("/api/telephones/bulk", json={"telephones": [entry, entry]}).json()
    assert first["code"] == expected and first["prison"] == "Fictional Jail West"
    numbers = [int(p["code"][6:]) for p in (first, *many)]
    assert numbers == list(range(numbers[0], numbers[0] + 3))
    renamed = client.patch(f"/api/facilities/{made.json()['code']}", json={"name": "Fictional Jail Hubballi"})
    assert renamed.json()["telephones"] == 3
    officer = sign_in("officer")
    assert officer.get(f"/api/telephones/{first['code']}").json()["prison"] == "Fictional Jail Hubballi"
    assert officer.get("/api/facilities").status_code == 200
    assert officer.post("/api/facilities", json={"name": "X", "is_demo": True}).status_code == 403
    assert officer.patch(f"/api/facilities/{made.json()['code']}", json={"name": "X"}).status_code == 403
    assert officer.get("/api/telephones/next-code").status_code == 403


def test_a_real_line_can_be_noted_but_never_used(sign_in):
    client, code = sign_in("officer"), station()
    assert sign_in("admin").patch(f"/api/telephones/{code}", json={"audio_source": "sip"}).json()["audio_source"] == "sip"
    reply = client.post("/api/live", json={"telephone_code": code, "scenario": "A"})
    assert reply.status_code == 409 and "No such connection exists" in reply.json()["detail"]


def test_old_telephones_get_their_facility_once():
    code = station(prison="Prison From Before")
    with SessionLocal() as db:
        db.execute(update(Telephone).where(Telephone.code == code).values(facility_id=None))
        db.query(SchemaMigration).delete()
        db.commit()
        assert migrations.run_pending(db) == [
            "0001_facilities_from_telephones", "0002_facilities_for_people_and_records",
            "0003_access_numbers_for_telephones"]
        phone = db.scalar(select(Telephone).where(Telephone.code == code))
        assert db.get(Facility, phone.facility_id).name == "Prison From Before"
        assert migrations.run_pending(db) == []


# --- Load ---------------------------------------------------------------------------------------------

def test_load_is_measured_and_restricted(sign_in, ears):
    client = sign_in("officer")
    monitor = start(client)
    monitor.clock.now = 6.0
    monitor.listen()
    now = client.get("/api/live/load").json()
    (call,) = now["calls"]
    assert call["code"] == monitor.code and call["speech_delay"] is not None
    assert now["speech"] == {"waiting": 0, "busy": False, "longest_wait_seconds": 0.0}
    assert now["speech_delay_average"] is not None
    assert sign_in("analyst").get("/api/live/load").status_code == 403


def test_a_card_that_cannot_be_read_is_not_invented(monkeypatch):
    monkeypatch.setattr(load.subprocess, "run", lambda *_, **__: (_ for _ in ()).throw(OSError()))
    assert load._ask_card() == load.UNKNOWN


@pytest.mark.parametrize("failures, state", [(2, "ended"), (99, "failed")])
def test_full_graphics_memory_is_waited_for_and_then_told(
        sign_in, ears, monkeypatch, failures, state):
    client = sign_in("officer")
    monitor = start(client)
    hear, tries = speech.transcribe_chunk, []

    def crowded(*request):
        tries.append(1)
        if len(tries) <= failures:
            raise RuntimeError("CUDA failed with error out of memory")
        return hear(*request)

    monkeypatch.setattr(speech, "MEMORY_WAITS", (0, 0))
    monkeypatch.setattr(speech, "transcribe_chunk", lambda *request: speech._patiently(
        lambda: crowded(*request)))
    monitor.clock.now = LENGTH
    monitor._keep_listening()
    if state == "ended":
        monitor._keep_thinking()
    done = session(client, monitor.code)
    assert done["state"] == state
    if state == "ended":  # every word is there although two tries failed
        assert [line["text"] for line in done["lines"]] == [said for *_, said in CALL]
    else:
        assert "ran out of memory" in done["error_message"] and len(tries) == 3


def test_an_overloaded_computer_takes_no_new_call(sign_in, ears, monkeypatch):
    client = sign_in("officer")
    monitor = start(client)
    monitor.clock.now = 15.0
    monkeypatch.setattr(get_settings(), "max_live_delay_seconds", 10)
    reply = client.post("/api/live", json={"telephone_code": station(), "scenario": "A"})
    assert reply.status_code == 409 and "15 seconds behind" in reply.json()["detail"]
    monitor.listen()
    assert client.post("/api/live", json={"telephone_code": station(), "scenario": "A"}).status_code == 201


def test_channels_go_with_the_conversation(sign_in, ears):
    monitor = start(sign_in("officer"))
    play_through(monitor)
    from app.services import retention

    with SessionLocal() as db:
        retention._empty(db, db.get(Recording, monitor.recording_id))
        db.commit()
        for table in (AudioSegment, SpeakerChannel):
            assert not db.scalars(select(table).where(table.recording_id == monitor.recording_id)).all()
        assert db.execute(text("select 1")).scalar() == 1
