"""Which languages a piece of transcript is written in, judged by its letters."""

import re

SCRIPTS = {
    "kn": re.compile(r"[\u0c80-\u0cff]+"),
    "hi": re.compile(r"[\u0900-\u097f]+"),
    "en": re.compile(r"[A-Za-z]{2,}"),
}


def written_in(text: str) -> list[str]:
    """Most used first. Kannada speech with English words usually gives both."""
    letters = {code: sum(map(len, script.findall(text))) for code, script in SCRIPTS.items()}
    return sorted((code for code, count in letters.items() if count), key=lambda c: -letters[c])


def of_lines(lines) -> list[str]:
    """All languages of a conversation, most used first. Lines need `text` and `language`."""
    amount: dict[str, int] = {}
    for line in lines:
        found = written_in(line.text)
        if line.language and line.language not in found:
            found.insert(0, line.language)
        for code in found:
            amount[code] = amount.get(code, 0) + len(line.text) // len(found)
    return sorted(amount, key=lambda code: -amount[code])
