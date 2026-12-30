"""Create the fictional scenario recordings in demo_audio/ (Windows only).

Usage: python -m app.make_demo_audio [--all]

Only missing files are made, so the ones already tested stay as they are. --all makes every file.
"""

import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

from app import voices
from app.core.config import BACKEND_DIR
from app.scenarios import SCENARIOS, parts

OUTPUT_DIR = BACKEND_DIR.parent / "demo_audio"
SAMPLE_RATE = 16_000
PAUSE_SECONDS = 0.7
WITHIN_SECONDS = 0.35  # between two languages in one line

# Reads a JSON list of {voice, text, path} and speaks each entry into its own WAV file.
SPEAK = """
param([string]$Jobs)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$speech = New-Object System.Speech.Synthesis.SpeechSynthesizer
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, 'Sixteen', 'Mono')
foreach ($job in (Get-Content -Raw -Encoding UTF8 $Jobs | ConvertFrom-Json)) {
    $speech.SelectVoice($job.voice)
    $speech.SetOutputToWaveFile($job.path, $format)
    $speech.Speak($job.text)
    $speech.SetOutputToNull()
}
$speech.Dispose()
"""


def pieces(scenario):
    """Every bit of speech in one voice, with a file name of its own."""
    for index, line in enumerate(scenario.lines):
        for number, (voice, text) in enumerate(parts(line)):
            yield f"{scenario.key}{index}-{number}.wav", voice, text


def main() -> None:
    if sys.platform != "win32":
        sys.exit("This uses the speech voices built into Windows.")
    OUTPUT_DIR.mkdir(exist_ok=True)
    chosen = [
        scenario for scenario in SCENARIOS
        if "--all" in sys.argv or not (OUTPUT_DIR / scenario.filename).is_file()
    ]
    for scenario in list(chosen):
        needed = {voice.partition(":")[0] for line in scenario.lines for voice, _ in parts(line)
                  if ":" in voice}
        if not all(voices.is_available(language) for language in needed):
            print(f"{scenario.filename}: skipped, its voice is not installed (see app/voices.py)")
            chosen.remove(scenario)
    if not chosen:
        sys.exit("There is nothing to make.")

    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        for scenario in chosen:
            for name, voice, text in pieces(scenario):
                language, _, pitch = voice.partition(":")
                if pitch:
                    voices.write(work / name, voices.speak(language, text, float(pitch)))
        jobs = [
            {"voice": voice, "text": text, "path": str(work / name)}
            for scenario in chosen
            for name, voice, text in pieces(scenario) if ":" not in voice
        ]
        (work / "jobs.json").write_text(json.dumps(jobs), encoding="utf-8")
        (work / "speak.ps1").write_text(SPEAK, encoding="utf-8")
        if jobs:
            subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(work / "speak.ps1"), "-Jobs", str(work / "jobs.json")],
                check=True,
            )

        for scenario in chosen:
            channels = 2 if scenario.sides else 1
            audio = np.zeros((int(SAMPLE_RATE * PAUSE_SECONDS), channels), "<i2")
            for index, line in enumerate(scenario.lines):
                sounds = []
                for number in range(len(parts(line))):
                    with wave.open(str(work / f"{scenario.key}{index}-{number}.wav")) as part:
                        sounds += [np.frombuffer(part.readframes(part.getnframes()), "<i2"),
                                   np.zeros(int(SAMPLE_RATE * WITHIN_SECONDS), "<i2")]
                sound = np.concatenate(
                    [*sounds, np.zeros(int(SAMPLE_RATE * PAUSE_SECONDS), "<i2")])
                turn = np.zeros((sound.size, channels), "<i2")
                turn[:, "PV".index(scenario.sides[index]) if scenario.sides else 0] = sound
                audio = np.concatenate([audio, turn])
            target = OUTPUT_DIR / scenario.filename
            with wave.open(str(target), "wb") as output:
                output.setnchannels(channels)
                output.setsampwidth(2)
                output.setframerate(SAMPLE_RATE)
                output.writeframes(audio.tobytes())
            print(f"{target.name}  {len(audio) / SAMPLE_RATE:.1f} s")


if __name__ == "__main__":
    main()
