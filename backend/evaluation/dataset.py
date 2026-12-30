"""Read the labelled conversations. Labels never reach the model: only `lines` are passed on."""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from app.models import Category
from app.services.analysis import Line

FOLDER = Path(__file__).parent / "dataset"
WORDS_PER_SECOND = 2.5


@dataclass(frozen=True)
class Example:
    id: str
    expected: str  # a category, "none" or "ambiguous"
    also: tuple[str, ...]  # other categories a careful reviewer could choose
    kind: str
    evidence: tuple[int, ...]  # line numbers from 0
    texts: tuple[str, ...]
    language: str
    sides: tuple[str | None, ...] = ()  # who says each line, where the set knows it

    @property
    def positive(self) -> bool:
        return self.expected not in ("none", "ambiguous")

    def lines(self) -> list[Line]:
        lines, at = [], 0.0
        for number, text in enumerate(self.texts):
            length = max(1.0, len(text.split()) / WORDS_PER_SECOND)
            lines.append(Line(number, round(at, 2), round(at + length, 2), text, None,
                              self.sides[number] if self.sides else None))
            at += length + 0.5
        return lines


def path(name: str) -> Path:
    return FOLDER / f"{name}.txt"


def fingerprint(name: str) -> str:
    return hashlib.sha256(path(name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def load(name: str) -> list[Example]:
    examples = []
    for block in re.split(r"^== ", path(name).read_text(encoding="utf-8"), flags=re.M)[1:]:
        head, *said = [line.strip() for line in block.splitlines() if line.strip()]
        marks = [re.match(r"([PV]): ", text) for text in said]
        texts = [text[3:] if mark else text for text, mark in zip(said, marks, strict=True)]
        sides = tuple({"P": "prison", "V": "visitor"}[m[1]] if m else None for m in marks)
        code, expected, also, kind, evidence = [part.strip() for part in head.split("|")]
        examples.append(Example(
            code, expected, () if also == "-" else tuple(also.split(",")), kind,
            () if evidence == "-" else tuple(int(n) - 1 for n in evidence.split(",")),
            tuple(texts), {"H": "hi", "K": "kn", "M": "mixed"}.get(code[0], "en"),
            sides if any(sides) else (),
        ))
    for example in examples:
        named = {*example.also, example.expected} - {"none", "ambiguous"}
        assert named <= set(Category), f"{example.id}: unknown category"
        assert all(0 <= n < len(example.texts) for n in example.evidence), example.id
        assert bool(example.evidence) == (example.expected != "none"), example.id
    return examples


def _shingles(example: Example) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", " ".join(example.texts).casefold())
    return {tuple(words[i:i + 3]) for i in range(len(words) - 2)}


def closest(first: list[Example], second: list[Example]) -> tuple[float, str, str]:
    """The most similar pair between two sets: share of three-word sequences in common."""
    left = [(e.id, _shingles(e)) for e in first]
    right = [(e.id, _shingles(e)) for e in second]
    return max((len(a & b) / len(a | b), i, j) for i, a in left for j, b in right)
