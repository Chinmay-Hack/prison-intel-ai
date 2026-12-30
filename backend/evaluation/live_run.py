"""Play the scenarios as simulated live calls through the real API, several at the same time.

    python -m evaluation.live_run http://localhost:8010 ABCDEF     one call after another
    python -m evaluation.live_run http://localhost:8010 AC+BE      two at once, then the next two
    python -m evaluation.live_run http://localhost:8010 GHI+       three two-sided calls at once

Creates real sessions, so point it at a backend that uses a copy of the database. The password is
read from backend/.env. For every call it measures how late the first alert came, how far the
transcription fell behind, and whether any words of another call appeared in the transcript.
"""

import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx

from app.core.config import get_settings
from app.scenarios import SCENARIOS

SCRIPT = {s.key: s for s in SCENARIOS}


def _words(text: str) -> set[str]:
    return {w for w in re.sub(r"[^\w\s\u0900-\u0dff]", " ", text.lower()).split() if len(w) > 3}


def foreign_words(key: str, heard: str, together: str) -> list[str]:
    """Words that only another call at the same time contains, and not this one."""
    own = _words(" ".join(SCRIPT[key].texts))
    others = _words(" ".join(text for k in together if k != key for text in SCRIPT[k].texts))
    return sorted(_words(heard) & (others - own))


def sides_heard(key: str, lines: list[dict]) -> str | None:
    """Speech given to the side that said it, by the words. Only for calls with two channels."""
    script = SCRIPT[key]
    if not script.sides:
        return None
    said = {side: _words(" ".join(t for t, s in zip(script.texts, script.sides, strict=True)
                                  if s == side)) for side in "PV"}
    right = clear = 0
    for line in lines:
        words = _words(line["text"])
        own, other = len(words & said["P"]), len(words & said["V"])
        if own != other:  # misheard lines share no word with either side
            clear += 1
            right += line["speaker"] == ("prison" if own > other else "visitor")
    return f"{right} of {clear}"


def follow(client: httpx.Client, phone: str, key: str, together: str, rows: list) -> None:
    reply = client.post("/api/live", json={"telephone_code": phone, "scenario": key})
    reply.raise_for_status()
    code, began, seen, behind = reply.json()["code"], time.perf_counter(), {}, 0.0
    slowest = 0.0
    while True:
        now = client.get(f"/api/live/{code}").json()
        passed = time.perf_counter() - began
        if now["work"]:
            behind = max(behind, now["work"]["behind_seconds"])
            slowest = max(slowest, now["work"]["speech_delay"] or 0.0)
        for alert in now["alerts"]:
            # The words end at end_seconds of the call, which plays at normal speed.
            seen.setdefault(alert["alert_code"], {
                "at": round(passed, 1), "delay": round(passed - alert["end_seconds"], 1),
                "first_engine": alert["analysis_engine"]})
        if now["state"] in ("ended", "failed"):
            break
        time.sleep(0.25)
    readings = now["readings"]
    first = min(seen.values(), key=lambda s: s["at"], default={})
    listed = client.get("/api/alerts", params={"telephone": phone, "q": code}).json()["items"]
    rows.append({
        "scenario": key, "language": SCRIPT[key].language, "telephone": phone, "session": code,
        "at_the_same_time": together, "state": now["state"],
        "audio_seconds": round(now["duration_seconds"], 1), "wall_seconds": round(passed, 1),
        "most_seconds_behind": behind, "lines": len(now["lines"]), "readings": len(readings),
        "failed_readings": sum(r["failed"] for r in readings),
        "mean_reading_seconds": round(sum(r["seconds"] for r in readings) / max(1, len(readings)), 1),
        "first_alert_at": first.get("at") and f"{first['at']} s", "delay_seconds": first.get("delay"),
        "alerts": [f"{a['category']} ({a['priority']}, {a['analysis_engine']})" for a in now["alerts"]],
        "expected": [c.value for c in SCRIPT[key].acceptable_categories],
        "alerts_on_this_telephone_only":
            {a["code"] for a in listed} == {a["alert_code"] for a in now["alerts"]}
            and all(a["telephone"]["code"] == phone and a["session_code"] == code for a in listed),
        "lines_on_the_right_side": sides_heard(key, now["lines"]),
        "side_of_the_alerts": [a["speakers"] for a in now["alerts"]],
        "most_speech_delay": slowest,
        "words_of_other_calls": foreign_words(
            key, " ".join(line["text"] for line in now["lines"]), together),
        "seen": seen,
    })


def graphics_memory() -> int:
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, check=False).stdout
    return int(out.split()[0]) if out.strip() else 0


def main() -> int:
    base, plan = sys.argv[1], sys.argv[2]
    client = httpx.Client(base_url=base, timeout=60, headers={"Origin": "http://localhost:5173"})
    client.post("/api/auth/login", json={
        "username": "superintendent", "password": get_settings().demo_user_password,
    }).raise_for_status()
    phones = [p["code"] for p in client.get("/api/telephones").json()["items"]
              if p["status"] == "idle"]
    rows: list[dict] = []
    groups = [g for g in plan.split("+") if g] if "+" in plan else [*plan]
    for group in groups:
        calls = [threading.Thread(target=follow, args=(client, phone, key, group, rows))
                 for phone, key in zip(phones, group, strict=False)]
        for call in calls:
            call.start()
        most = 0
        while any(call.is_alive() for call in calls):
            most = max(most, graphics_memory())
            time.sleep(1)
        for row in rows[-len(group):]:
            row["graphics_memory_mb"] = most
            print({k: v for k, v in row.items() if k != "seen"}, flush=True)
    model = get_settings().ollama_model.replace(":", "-")
    target = Path(__file__).parent / "results" / f"live--{plan.strip('+').replace('+', '_')}--{model}.json"
    target.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
