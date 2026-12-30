"""Fixed emergency phrases that are always checked, whether or not the AI model works.

This is not AI. It exists so that an unavailable or mistaken model cannot silently hide a call
for help. It covers only emergencies, needs a whole phrase, and says which phrase it heard.
"""

import re

from app.models import Category, Priority
from app.services.analysis.schema import Finding, Line

ENGINE = "emergency-phrases"
NEARBY = 2


def _pattern(*parts: str) -> re.Pattern:
    return re.compile("|".join(f"(?:{part})" for part in parts), re.IGNORECASE)


# What was heard, written to complete "The words ...", and the phrases themselves.
PHRASES = {
    "say that someone is not breathing or not responding": _pattern(
        r"\b(is|am|are|'s|'m|he|she) (not|hardly|barely) (breathing|responding|moving|answering)",
        r"\b(can't|cannot|can not|doesn't|does not|won't) (breathe|wake up|get (any )?air)\b",
        r"\b(is|he's|she's) (unconscious|suffocating|choking)\b", r"\bbreathing very badly\b",
        r"\blips are (turning )?blue\b", r"साँस (ठीक से )?नहीं", r"सांस (ठीक से )?नहीं",
        r"बेहोश (है|हो गया|हो गई)", r"ಉಸಿರಾಡಲು ಆಗುತ್ತಿಲ್ಲ", r"ಉಸಿರಾಡುತ್ತಿಲ್ಲ", r"ಪ್ರಜ್ಞೆ (ಇಲ್ಲ|ತಪ್ಪಿ)",
        r"ಉಸಿರಾಡೋ(ಕೆ|ಕ್ಕೆ) ಆ\S{0,8}ಿಲ್ಲ",  # as spoken, however the verb was misheard
        r"ಉಸಿರಾಟ (ನಿಂತ|ಇಲ್ಲ)", r"ಎಚ್ಚರ (ಇಲ್ಲ|ಆಗ್ತಿಲ್ಲ)",
    ),
    "ask for medical help": _pattern(
        r"\b(call|get|need|send|fetch) (for )?(a |an |the )?(doctor|ambulance|nurse|medic)\b"
        r".{0,25}(!|\bnow\b|\bquick|\bhurry\b|\bfast\b|\bimmediately\b)",
        r"\b(is having|having) a (heart attack|seizure|stroke)\b",
        r"\b(is )?bleeding (badly|heavily|a lot|to death)\b", r"\bwon't stop bleeding\b",
        r"डॉक्टर को (जल्दी )?बुलाओ", r"ವೈದ್ಯರನ್ನು (ಬೇಗ )?ಕರೆ",
        r"(ಡಾಕ್ಟರ್|ಡಾಕ್ಟರನ್ನ|ಆಂಬುಲೆನ್ಸ್) ?(ನ್ನ|ಗೆ|ನ)? ?(ಬೇಗ )?(ಕರೀರಿ|ಕರೆಯಿರಿ|ಕಳಿಸಿ|ಕರೆಸಿ)",
    ),
    "call for help": _pattern(
        r"\b(help me|help us)\b.{0,12}!", r"^\W*help\b\W*!", r"\bsomebody help\b",
        r"\bwe need help (in|now|here|at)\b", r"\bplease send (someone|somebody|help)\b",
        r"\bthey('re| are) (going to|gonna) kill me\b", r"\bi('m| am) not safe\b",
        r"बचाओ", r"मदद करो", r"ಕಾಪಾಡಿ", r"ಸಹಾಯ ಮಾಡಿ",
    ),
    "speak of ending one's own life": _pattern(
        r"\bi('m| am|'ll| will| want to| wanna)( going to| gonna)? (kill myself|end my life|end it all|"
        r"hang myself)\b",
        r"\b(don't|do not) want to live (any ?more|any longer)\b",
        r"\b(took|swallowed) (all|the whole) .{0,25}(tablets|pills)\b",
        r"आत्महत्या कर", r"ಆತ್ಮಹತ್ಯೆ ಮಾಡಿ",
    ),
    "report a fire": _pattern(
        r"\bfire!", r"\bthere('s| is) (a )?(fire|smoke) (in|coming|from|under)\b",
        r"आग लग (गई|गयी)", r"ಬೆಂಕಿ (ಬಿದ್ದಿದೆ|ಹತ್ತಿದೆ)",
    ),
}
# Talk about a story, a game, a lesson, the past or an "if" is not somebody calling for help now.
NOT_NOW = _pattern(
    r"\b(film|movie|serial|episode|scene|novel|story|play|match|over|team|goal|wicket)\b",
    r"\b(if|would|imagine|drill|course|lesson)\b",
    r"\b(yesterday|last (week|month|year|night)|years? ago|used to)\b",
    r"फ़िल्म|फिल्म|मैच", r"ಸಿನಿಮಾ|ಪಂದ್ಯ",
)


def check(lines: list[Line]) -> list[Finding]:
    """At most one warning per conversation passage, citing the lines that hold the phrases."""
    spoken = [line.text.replace("’", "'") for line in lines]
    both = [" ".join(filter(None, (line.text, line.english))).replace("’", "'") for line in lines]
    heard: list[tuple[int, str]] = []
    for i in range(len(lines)):
        # The machine translation is often wrong. It may add a warning, but an "if" that nobody
        # said must not silence what was really heard.
        for texts in (spoken, both):
            label = next((name for name, pattern in PHRASES.items() if pattern.search(texts[i])), None)
            around = texts[max(0, i - NEARBY):i + NEARBY + 1]
            if label and not any(NOT_NOW.search(other) for other in around):
                heard.append((i, label))
                break

    groups: list[list[tuple[int, str]]] = []
    for item in heard:
        if groups and item[0] - groups[-1][-1][0] <= NEARBY + 1:
            groups[-1].append(item)
        else:
            groups.append([item])
    return [
        Finding(
            category=Category.EMERGENCY_DISTRESS, priority=Priority.CRITICAL,
            lines=[lines[i].number for i, _ in group],
            reasoning=f"The words {' and '.join(dict.fromkeys(label for _, label in group))}.",
            uncertainties=[
                "Found by a fixed list of emergency phrases, not by the AI model.",
                "The words alone do not show how serious the situation is.",
            ],
        )
        for group in groups
    ]
