"""The local model, with Ollama's answers replaced: evidence, failures, context and safeguards.

The real model is measured separately, with evaluation/run.py.
"""

import json

import httpx
import numpy as np
import pytest
from pydantic import ValidationError
from sqlalchemy import select
from test_live import advance, begin, play_through, quiet, session  # noqa: F401
from test_recordings import read, run, speak, upload

from app.core.config import Settings, get_settings
from app.db import SessionLocal
from app.models import Alert, ModelEvaluation
from app.services import analysis, live, speech
from app.services.analysis import context, evidence, ollama, prompts
from evaluation import dataset, metrics

LINES = ("We should meet him tomorrow.", "He usually walks alone.", "Then we corner him.")


def passage(quote=LINES[2], line=2, **changes):
    return {"evidence": [{"line": line, "quote": quote}], "meaning": "They plan to trap somebody.",
            "setting": "real_and_current", "verdict": "alert", "category": "planned_violence",
            "severity": "high", "confidence": 0.8, "signs": [], "wording": "understood", "uncertainty": "Who is meant is unknown.",
            **changes}


def qwen(monkeypatch, *answers, models=("qwen3:4b",)):
    """Real client, canned network. An answer is a list of passages, text, a status or an error."""
    sent, waiting = [], list(answers)

    def handler(request):
        if request.url.path == "/api/version":
            return httpx.Response(200, json={"version": "test"})
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [
                {"name": name, "digest": "abc", "details": {"quantization_level": "Q4_K_M"}}
                for name in models]})
        if request.url.path == "/api/ps":
            return httpx.Response(200, json={"models": [
                {"name": "qwen3:4b", "size": 4 * 1024**3, "size_vram": 4 * 1024**3}]})
        sent.append(json.loads(request.content))
        answer = waiting.pop(0) if len(waiting) > 1 else waiting[0]
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, int):
            return httpx.Response(answer, json={"error": "requires more system memory"})
        reason = "stop"
        if answer == "cut off":
            reason = "length"
        content = answer if isinstance(answer, str) else json.dumps(
            {"reasoning": "r", "summary": "People talk.", "passages": answer})
        return httpx.Response(200, json={
            "message": {"role": "assistant", "content": content}, "done_reason": reason,
            "prompt_eval_count": 10, "eval_count": 5, "load_duration": 0})

    monkeypatch.setattr(get_settings(), "ai_provider", "ollama")
    monkeypatch.setattr(ollama, "_client", lambda timeout: httpx.Client(
        base_url="http://localhost:11434", transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(analysis, "_latest", None)
    return sent


# --- Evidence -----------------------------------------------------------------------------------

def test_the_request_and_a_good_answer(monkeypatch):
    sent = qwen(monkeypatch, [passage()])
    outcome = analysis.analyze(read(*LINES), "en")
    (finding,) = outcome.result.findings
    assert outcome.status == "completed" and outcome.engine == "qwen3:4b"
    assert outcome.prompt_version == prompts.PROMPT_VERSION
    assert finding.lines == [2] and finding.confidence == 0.8 and finding.recommended_review
    request = sent[0]  # a second look at the finding follows, see below
    assert request["think"] is False and request["options"]["temperature"] == 0
    assert request["format"]["properties"]["3_passages"]
    asked = request["messages"][1]["content"]
    assert all(line in asked for line in LINES) and "[2] 00:08" in asked


def test_the_same_concern_twice_in_one_answer_is_one_finding(monkeypatch):
    both = {"evidence": [{"line": 1, "quote": LINES[1]}, {"line": 2, "quote": LINES[2]}]}
    qwen(monkeypatch, [passage(), passage(**both), passage(category="escape_discussion")])
    findings = analysis.analyze(read(*LINES), "en").result.findings
    assert [(f.category, f.lines) for f in findings] == [
        ("planned_violence", [1, 2]), ("escape_discussion", [2])]


def checked(kind="real_and_current", holds="yes", category="planned_violence", fits="no"):
    return json.dumps({"1_topic": "A match.", "2_passages": [
        {"1_number": 1, "2_kind": kind, "3_ordinary": "They meet a friend.",
         "4_fits": fits, "5_harm": "Nobody.", "6_category": category,
         "7_holds": holds}]})


@pytest.mark.parametrize("second, kept", [
    (checked(), ["planned_violence"]),
    (checked("sport_or_game", "no"), []),  # harmless talk, and both answers say so
    (checked("sport_or_game", "yes"), ["planned_violence"]),  # in doubt an officer listens
    (checked("real_and_current", "no"), ["planned_violence"]),
    (checked(category="threatening_statement"), ["threatening_statement"]),
    (checked(category="escape_discussion"), ["planned_violence"]),  # not one of the close ones
    ("no answer that can be read", ["planned_violence"]), (500, ["planned_violence"]),
])
def test_the_second_look(monkeypatch, second, kept):
    sent = qwen(monkeypatch, [passage()], second)
    outcome = analysis.analyze(read(*LINES), "en")
    assert [f.category for f in outcome.result.findings] == kept
    assert outcome.status == "completed" and len(sent) == 2
    assert "marked as planned_violence" in sent[1]["messages"][1]["content"]
    if not kept:
        assert "Second look" in outcome.result.considered[-1].reason


def test_an_unclear_passage_waits_during_a_call_but_an_emergency_does_not(monkeypatch):
    for category, waits in (("planned_violence", 1), ("emergency_distress", 0)):
        qwen(monkeypatch, [passage(category=category)], checked("too_little_to_tell", "no", category))
        result = analysis.analyze(read(*LINES), "en", ongoing=True).result
        assert (len(result.unclear), len(result.findings)) == (waits, 1 - waits)


def test_nothing_found_needs_no_second_look(monkeypatch):
    assert len(qwen(monkeypatch, [])) == 0
    sent = qwen(monkeypatch, [])
    analysis.analyze(read(*LINES), "en")
    assert len(sent) == 1


def test_long_speech_is_cut_at_pauses(monkeypatch):
    """Whisper stops silently after a fixed amount of Kannada text, so pieces must stay short."""
    from faster_whisper import vad
    spoken = [(0, 5), (5.5, 11), (12, 17), (18, 23), (30, 40)]
    monkeypatch.setattr(vad, "get_speech_timestamps", lambda *a, **k: [
        {"start": int(s * speech.SAMPLE_RATE), "end": int(e * speech.SAMPLE_RATE)}
        for s, e in spoken])
    cuts = speech._pieces(np.zeros(16))
    pieces = list(zip(cuts[::2], cuts[1::2], strict=True))
    assert all(e - s <= speech.LONGEST_PIECE_SECONDS for s, e in pieces)
    assert all(any(s <= a and b <= e for s, e in pieces) for a, b in spoken)  # nothing is lost


def test_invented_quotes_never_become_evidence(monkeypatch):
    qwen(monkeypatch, [passage("I will bring a gun."), passage("He usually walks alone", 0)])
    outcome = analysis.analyze(read(*LINES), "en")
    # The first was never said. The second was said, but in another line than the model claims.
    assert [f.lines for f in outcome.result.findings] == [[1]]
    assert "1 finding(s) were discarded" in outcome.note
    assert outcome.details["quotes_invented"] == 1 and outcome.details["quotes_moved"] == 1


@pytest.mark.parametrize("quote, line, expected", [
    ("Then we corner him", 2, 2), ("then we CORNER him!", 0, 2), ("Then we cornr him.", 2, 2),
    ("him", 99, 2), ("[1] 00:04 He usually walks", 1, 1), ("We attack him at night with knives", 2, None), ("", 1, None), ("?!", 1, None),
    ("We should meet him tomorrow. He usually", 0, 0),
])
def test_quotes_are_found_or_refused(quote, line, expected):
    assert evidence.locate(quote, line, read(*LINES)) == expected


def test_quotes_in_kannada_and_hindi():
    lines = read("ನೀನು ಅಧಿಕಾರಿಗೆ ಏನು ಹೇಳಿದೆ?", "अगली बार मेरा नाम लिया तो ज़िंदा नहीं बचोगे।")
    assert evidence.locate("ಅಧಿಕಾರಿಗೆ ಏನು", 0, lines) == 0
    assert evidence.locate("ज़िंदा नहीं बचोगे", 0, lines) == 1
    assert evidence.locate("मैं तुम्हें मार दूँगा कल", 1, lines) is None


# --- Failures -----------------------------------------------------------------------------------

@pytest.mark.parametrize("answer, expected", [
    ("not json", "required format"), ("cut off", "cut off"), ('{"summary": "x"}', "required format"),
    ([passage(category="bad_mood")], "required format"),
    ([passage(severity="extreme")], "required format"),
    ([passage(confidence=7)], "required format"), (500, "memory"), (404, "ollama pull"),
    (httpx.ReadTimeout("slow"), "in time"), (httpx.ConnectError("off"), "not running"),
])
def test_a_failure_is_a_failure(monkeypatch, answer, expected):
    qwen(monkeypatch, answer)
    outcome = analysis.analyze(read(*LINES), "en")
    assert outcome.status == "failed" and expected in outcome.note
    assert outcome.result.findings == [] and outcome.engine == "qwen3:4b"
    assert analysis.connection().state == "failing"


def test_a_wordy_explanation_is_shortened_not_refused(monkeypatch):
    qwen(monkeypatch, [passage(meaning="word " * 400)])
    (finding,) = analysis.analyze(read(*LINES), "en").result.findings
    assert len(finding.reasoning) <= 600 and finding.reasoning.endswith("…")


def test_one_broken_answer_is_asked_again(monkeypatch):
    sent = qwen(monkeypatch, "oops", [passage()])
    outcome = analysis.analyze(read(*LINES), "en")
    assert outcome.status == "completed" and len(outcome.result.findings) == 1
    assert sent[0]["options"]["seed"] != sent[1]["options"]["seed"]


def test_a_failed_recording_says_so_and_still_warns_of_an_emergency(sign_in, monkeypatch):
    client = sign_in("officer")
    speak(monkeypatch, [(t, None) for t in ("Come quickly.", "He is not breathing!", "Which cell?")])
    qwen(monkeypatch, httpx.ConnectError("off"))
    code = upload(client).json()["code"]
    run(code)
    recording = client.get(f"/api/recordings/{code}").json()
    assert recording["status"] == "completed" and recording["analysis"]["failed"]
    (finding,) = recording["findings"]
    assert finding["category"] == "emergency_distress" and finding["lines"] == [1]
    alert = client.get(f"/api/alerts/{finding['alert_code']}").json()
    assert alert["analysis_engine"] == "emergency-phrases" and not alert["provenance"]["is_ai"]
    client = sign_in("superintendent")
    page = client.get("/api/intelligence").json()
    assert page["counts"]["failed"] >= 1
    assert code not in [item["recording_code"] for item in
                        client.get("/api/intelligence?outcome=clear").json()["items"]]


def test_status_follows_ollama(sign_in, monkeypatch):
    client = sign_in("admin")
    qwen(monkeypatch, [], models=("other:1b",))
    missing = client.post("/api/intelligence/engine/check").json()
    assert missing["state"] == "failing" and "ollama pull qwen3:4b" in missing["detail"]
    sent = qwen(monkeypatch, "ready")
    engine = client.get("/api/intelligence/engine").json()
    assert engine["state"] == "unchecked" and engine["provider"] == "ollama" and engine["is_local"]
    engine = client.post("/api/intelligence/engine/check").json()
    assert engine["state"] == "working" and engine["on_gpu"] == 1 and engine["memory_gb"] == 4
    assert "ready" in sent[0]["messages"][0]["content"]
    # Ollama is closed after it had worked.
    monkeypatch.setattr(analysis, "_pinged", (-999.0, True))
    monkeypatch.setattr(ollama, "is_running", lambda: False)
    assert client.get("/api/intelligence/engine").json()["state"] == "failing"
    health = client.get("/api/system/health").json()
    part = next(p for p in health["components"] if p["key"] == "analysis")
    assert part["status"] == "down" and health["status"] != "down"


def test_only_administrators_get_the_technical_details(sign_in, monkeypatch):
    qwen(monkeypatch, "ready")
    admin = sign_in("admin")
    assert admin.post("/api/intelligence/engine/check").json()["model"] == "qwen3:4b"
    assert any(part["detail"] for part in admin.get("/api/system/health").json()["components"])
    for name in ("officer", "superintendent", "analyst"):
        client = sign_in(name)
        shown = client.get("/api/intelligence/engine").json()
        assert shown == {"provider": "ollama", "is_local": True, "state": "working", "model": None,
                         "prompt_version": None, "memory_gb": None, "on_gpu": None, "detail": "",
                         "checked_at": None}
        for part in client.get("/api/system/health").json()["components"]:
            assert part["detail"] == "" and part["latency_ms"] is None
    for name in ("superintendent", "analyst"):
        assert sign_in(name).get("/api/intelligence").json()["engine"]["model"] is None
    assert "gpu_name" not in sign_in("officer").get("/api/live/load").json()


# --- Nothing leaves the computer --------------------------------------------------------------------

@pytest.mark.parametrize("value", [
    {"ollama_base_url": "https://example.com"}, {"ollama_base_url": "http://192.168.1.9:11434"},
    {"ollama_base_url": "http://localhost.example.com"}, {"ollama_model": "qwen3-coder:480b-cloud"},
])
def test_only_a_local_model_is_accepted(value):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **value)


def test_a_cloud_key_alone_changes_nothing(monkeypatch):
    monkeypatch.delenv("AI_PROVIDER")
    assert Settings(_env_file=None, anthropic_api_key="x").ai_provider == "ollama"


# --- Context ----------------------------------------------------------------------------------------

def test_long_conversations_are_read_in_overlapping_parts(monkeypatch):
    lines = read(*(f"This is sentence number {i} of a long talk." for i in range(60)))
    monkeypatch.setattr(get_settings(), "ollama_part_tokens", 400)
    sent = qwen(monkeypatch, [])
    memory = analysis.Memory()
    first = analysis.analyze(lines[:50], "en", ongoing=True, memory=memory)
    count = len(sent)
    assert first.details["parts"] == count > 1
    asked = [request["messages"][1]["content"] for request in sent]
    assert all(any(f"number {i} of" in text for text in asked) for i in range(50))
    assert "Before these lines: People talk." in asked[1]
    assert "still going on" not in asked[0] and "still going on" in asked[-1]
    # More of the call arrives: finished parts are remembered, not read again.
    analysis.analyze(lines, "en", ongoing=True, memory=memory)
    assert len(sent) - count < count


def test_parts_cover_everything_even_a_giant_line():
    lines = read("word " * 3000, "short", "ಸಹಾಯ " * 500, "end")
    ranges = context.parts(lines, 500)
    assert {n for start, end in ranges for n in range(start, end)} == {0, 1, 2, 3}


def test_live_context_updates_one_alert(sign_in, monkeypatch):
    client = sign_in("officer")
    sent = qwen(
        monkeypatch,
        [passage("Two.", 1, verdict="unclear", uncertainty="No target yet.")],
        [passage("Three.", 2, severity="medium")],
        [passage("Three.", 2, evidence=[{"line": 2, "quote": "Three."},
                                        {"line": 3, "quote": "Four."}], severity="critical")],
    )
    monitor, _ = begin(client, monkeypatch, ["One.", "Two.", "Three.", "Four.", "Five."])
    advance(monitor, 8.5)
    now = session(client, monitor.code)
    assert now["alerts"] == [] and now["readings"][0]["unclear"][0]["reason"] == "No target yet."
    play_through(monitor)
    assert all("One." in request["messages"][1]["content"] for request in sent)
    assert "Already reported" in sent[-1]["messages"][1]["content"]
    (raised,) = session(client, monitor.code)["alerts"]
    assert raised["lines"] == [2, 3] and raised["priority"] == "critical"
    origin = client.get(f"/api/alerts/{raised['alert_code']}").json()["provenance"]
    assert origin["is_ai"] and origin["prompt_version"] == prompts.PROMPT_VERSION
    assert origin["session_code"] == monitor.code and origin["model_confidence"] == 0.8
    assert origin["context_lines"] == [0, 1] and origin["evidence_line_count"] == 2


def test_a_live_failure_is_told_and_recovers(sign_in, monkeypatch):
    client = sign_in("officer")
    qwen(monkeypatch, httpx.ReadTimeout("slow"), [])
    monitor, _ = begin(client, monkeypatch, ["One.", "Two.", "Three.", "Four."])
    advance(monitor, 8.5)
    assert session(client, monitor.code)["readings"][0]["failed"]
    play_through(monitor)
    done = session(client, monitor.code)
    assert done["state"] == "ended" and not done["readings"][-1]["failed"]
    assert live.NOT_READ not in (done["notice"] or "")


def test_a_call_whose_last_reading_failed_is_not_called_clear(sign_in, monkeypatch):
    client = sign_in("officer")
    qwen(monkeypatch, 500)
    monitor, _ = begin(client, monkeypatch, ["One.", "Two.", "Three."])
    play_through(monitor)
    done = session(client, monitor.code)
    assert done["state"] == "ended" and live.NOT_READ in done["notice"]


# --- Emergency phrases ------------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "He is not breathing!", "Call a doctor, quickly!", "I am going to kill myself.",
    "Please send someone to block two.", "There is smoke coming in.", "Help! Help!",
    "डॉक्टर को बुलाओ, वह बेहोश है", "ವೈದ್ಯರನ್ನು ಕರೆಯಿರಿ!",
    "ಈಗ ಉಸಿರಾಡೋಕೆ ಆಗ್ತಿಲ್ಲ", "ಇಗಾ ಉಸಿರಾಡೋಕೆ ಆತ್ತಿಲ್ಲ.",  # as said, and as large-v3 wrote it
])
def test_emergency_phrases(text):
    (finding,) = analysis.emergencies(read("Hello.", text))
    assert finding.lines == [1] and finding.priority == "critical"
    assert "not by the AI model" in finding.uncertainties[0]


@pytest.mark.parametrize("texts", [
    ["The heat is killing me."], ["Can you help me with this letter?"],
    ["In the film he is not breathing, but he wakes up."], ["I need a doctor's note."],
    ["If there is a fire in the block, call the guard now."], ["He killed them in the last over."],
    ["Last year he was ill.", "They had to call an ambulance, quickly."],
])
def test_everyday_talk_is_no_emergency(texts):
    assert analysis.emergencies(read(*texts)) == []


def test_the_warning_does_not_wait_for_the_model_and_merges_with_it(sign_in, monkeypatch):
    client = sign_in("officer")
    monitor, _ = begin(client, monkeypatch, ["Hello there.", "He is not breathing!", "Which cell?"])
    qwen(monkeypatch, [passage("He is not breathing!", 1, category="emergency_distress",
                               severity="critical", meaning="A person needs medical help.")])
    monitor.clock.now += 9
    monitor.listen()  # nothing was analyzed yet
    (early,) = session(client, monitor.code)["alerts"]
    assert early["analysis_engine"] == "emergency-phrases"
    play_through(monitor)
    (alert,) = session(client, monitor.code)["alerts"]
    assert alert["alert_code"] == early["alert_code"] and alert["analysis_engine"] == "qwen3:4b"
    assert alert["reasoning"] == "A person needs medical help."


def test_the_model_cannot_silence_a_warning(sign_in, monkeypatch):
    client = sign_in("officer")
    monitor, _ = begin(client, monkeypatch, ["Hello there.", "He is not breathing!", "Which cell?"])
    qwen(monkeypatch, [passage("He is not breathing!", 1, verdict="harmless")])
    play_through(monitor)
    (alert,) = session(client, monitor.code)["alerts"]
    assert alert["status"] == "pending"
    history = client.get(f"/api/alerts/{alert['alert_code']}").json()["actions"]
    assert "did not report this passage" in history[-1]["note"]


# --- Who may see it -----------------------------------------------------------------------------------

def test_administrators_see_the_engine_but_no_conversations(sign_in, monkeypatch):
    qwen(monkeypatch, [])
    admin = sign_in("admin")
    for url in ("/api/intelligence/engine", "/api/intelligence/evaluation"):
        assert admin.get(url).status_code == 200
    for name in ("admin", "officer"):
        assert sign_in(name).get("/api/intelligence").status_code == 403


# --- The evaluation itself ----------------------------------------------------------------------------

def test_the_two_person_sets_name_a_side_for_every_line_and_stay_apart():
    tune, final = dataset.load("duo_tune"), dataset.load("duo_final")
    for example in (*tune, *final):
        assert len(example.sides) == len(example.texts)
        assert set(example.sides) == {"prison", "visitor"}, example.id
    assert {e.language for e in final} == {"kn", "mixed", "en"}
    for name in ("dev", "tune", "test", "languages", "final", "duo_tune"):
        assert dataset.closest(dataset.load(name), final)[0] < 0.2, name


def test_the_model_reads_who_spoke_and_which_languages():
    example = next(e for e in dataset.load("duo_tune") if e.language == "mixed")
    text = ollama.request_text(example.lines(), None, [], False, "")
    assert "INMATE TELEPHONE: " in text and "OUTSIDE CALLER: " in text
    assert "kn mixed with en" in text


def test_a_wrong_machine_translation_cannot_mislead_the_model():
    line = analysis.Line(0, 0.0, 2.0, "ನಾನು ಹಿಂದಿನ ಗೇಟ್ ಹತ್ತಿರ ಕಾಯ್ತೀನಿ", "Get ready for the surgery.", "visitor")
    text = ollama.request_text([line], "kn", [], False, "")
    assert "ಗೇಟ್" in text and "surgery" not in text


def test_the_datasets_are_large_separate_and_complete():
    dev, test, other = (dataset.load(name) for name in ("dev", "test", "languages"))
    assert len(dev) + len(test) >= 100 and len(other) == 20
    assert len({e.id for e in (*dev, *test, *other)}) == len(dev) + len(test) + len(other)
    for examples in (dev, test):
        assert {e.expected for e in examples} >= {*map(str, analysis.schema.Category), "none"}
    assert dataset.closest(dev, test)[0] < 0.2


def test_the_final_set_was_never_seen_before():
    final = dataset.load("final")
    assert {e.expected for e in final} >= {*map(str, analysis.schema.Category), "none"}
    assert {e.language for e in final} == {"en", "hi", "kn"}
    for name in ("dev", "tune", "test", "languages"):
        assert dataset.closest(dataset.load(name), final)[0] < 0.2, name


def test_no_test_conversation_or_label_is_in_the_prompt():
    told = evidence.plain(prompts.DEFAULT.system + prompts.CHECK)
    for example in (*dataset.load("test"), *dataset.load("final"),
                    *dataset.load("duo_final")):
        for text in example.texts:
            if len(text.split()) >= 5:
                assert evidence.plain(text) not in told, example.id


def test_the_figures_add_up():
    def example(code, expected, also=()):
        return dataset.Example(code, expected, also, "k", (0,), ("a", "b"), "en")

    def alert(category, lines=(0,), priority="high"):
        return {"category": category, "priority": priority, "lines": list(lines), "confidence": 0.9}

    examples = [
        example("1", "escape_discussion"), example("2", "threatening_statement", ("intimidation_coercion",)),
        example("3", "emergency_distress"), example("4", "none"), example("5", "none"),
        example("6", "ambiguous"),
    ]
    predictions = [
        metrics.Prediction("1", [alert("escape_discussion", (0, 1))]),
        metrics.Prediction("2", [alert("intimidation_coercion")]), metrics.Prediction("3", []),
        metrics.Prediction("4", [alert("escape_discussion")]), metrics.Prediction("5", []),
        metrics.Prediction("6", [], unclear=[{}]),
    ]
    result = metrics.evaluate(examples, predictions)
    assert result["detection"] | {"tp": 2, "fp": 1, "fn": 1, "tn": 1} == result["detection"]
    assert result["detection"]["precision"] == result["detection"]["recall"] == 0.667
    assert result["right_category"]["count"] == 2 and result["emergency_recall"] == 0
    assert result["evidence"]["precision"] == 0.667 and result["evidence"]["recall"] == 1
    assert result["per_category"]["threatening_statement"]["fn"] == 1
    assert result["per_category"]["intimidation_coercion"]["fp"] == 0  # an accepted alternative
    assert result["confusion"]["none"] == {"escape_discussion": 1, "none": 1}
    assert result["ambiguous_outcomes"] == {"listed as unclear": 1}
    low, high = result["detection"]["recall_95"]
    assert low < 0.667 < high


def test_a_saved_evaluation_is_shown(sign_in):
    with SessionLocal() as db:
        db.add(ModelEvaluation(dataset="test", dataset_sha256="x", setup="app", engine="qwen3:4b",
                               prompt_version="v", metrics={"model": {}}))
        db.commit()
    shown = sign_in("officer").get("/api/intelligence/evaluation").json()
    assert shown["engine"] == "qwen3:4b" and shown["dataset"] == "test"


def test_alerts_keep_the_speech_clarity(sign_in, monkeypatch):
    client = sign_in("officer")
    speak(monkeypatch, [(t, None, 0.9) for t in LINES])
    qwen(monkeypatch, [passage()])
    code = upload(client).json()["code"]
    run(code)
    with SessionLocal() as db:
        alert = db.scalar(select(Alert).join(Alert.recording).where(Alert.recording.has(code=code)))
        assert alert.context_completeness == "whole" and alert.transcription_clarity == 0.9
        assert alert.model_confidence == 0.8 and alert.analyzed_at


def test_one_plan_told_over_several_lines_is_one_alert(sign_in, monkeypatch):
    client = sign_in("officer")
    qwen(monkeypatch, [passage("Two.", 1, severity="medium")],
         [passage("Three.", 2, severity="medium"),
          passage("Four.", 3, severity="critical")])
    monitor, _ = begin(client, monkeypatch, ["One.", "Two.", "Three.", "Four.", "Five."])
    play_through(monitor)
    (alert,) = session(client, monitor.code)["alerts"]
    assert {2, 3} <= set(alert["lines"]) and alert["priority"] == "critical"
    assert evidence.near([5, 6], [8, 9]) and not evidence.near([1], [4])


def test_a_wrong_translation_does_not_silence_an_emergency():
    line = analysis.Line(0, 0, 2, "ಎದೆ ನೋವು ಅಂತಿದ್ದ ಈಗ ಉಸಿರಾಡೋಕೆ ಆಗ್ತಿಲ್ಲ.",
                         "If you say so, then I will not be able to breathe.", "prison")
    assert len(analysis.emergencies([line])) == 1
    film = analysis.Line(1, 3, 5, "ಅದು ಸಿನಿಮಾ.", "It is a film.", "visitor")
    assert analysis.emergencies([line, film]) == []
