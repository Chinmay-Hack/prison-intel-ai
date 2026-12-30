"""Check every quote against the transcript, so invented evidence never reaches an officer."""

import re
import unicodedata
from difflib import SequenceMatcher

from app.services.analysis.schema import Line

NEAR = 2  # lines apart at which the same kind of concern is still one concern
CLOSE_ENOUGH = 0.85  # share of the quote that must be found in the line, in order
PREFIX = re.compile(r"^\s*\[\d+\]\s*(\d+:\d+)?\s*")  # the model may copy the line's number and time


def plain(text: str) -> str:
    # \w alone would drop the vowel signs of Hindi and Kannada, which are marks, not letters.
    kept = (c if c.isalnum() or unicodedata.category(c).startswith("M") else " " for c in text)
    return re.sub(r"\s+", " ", "".join(kept)).strip().casefold()


def near(a: list[int], b: list[int]) -> bool:
    return min(a) - NEAR <= max(b) and max(a) + NEAR >= min(b)


def _is_in(quote: str, line: Line) -> bool:
    wanted = plain(quote)
    if len(wanted) < 2:
        return False
    for text in filter(None, (line.text, line.english)):
        said = plain(text)
        if wanted in said:
            return True
        # A quote may run over the end of the line, or differ in a letter.
        if said and len(said) > 8 and said in wanted:
            return True
        matched = sum(
            block.size for block in SequenceMatcher(None, wanted, said, False).get_matching_blocks()
            if block.size > 2
        )
        if matched / len(wanted) >= CLOSE_ENOUGH:
            return True
    return False


def locate(quote: str, claimed: int, lines: list[Line]) -> int | None:
    """The line that really holds this quote, or None when nobody said it."""
    quote = PREFIX.sub("", quote)
    by_number = {line.number: line for line in lines}
    if claimed in by_number and _is_in(quote, by_number[claimed]):
        return claimed
    holding = [line.number for line in lines if _is_in(quote, line)]
    return min(holding, key=lambda number: abs(number - claimed)) if holding else None
