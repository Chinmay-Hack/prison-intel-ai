"""Fit long conversations into the model's limited memory without losing what came before.

A conversation that fits is always read whole. A longer one is read in overlapping parts, in
order. Each later part starts with a summary of the earlier ones and the concerns found there.
Finished parts of a running call are remembered, so only the newest part is read again.
"""

import re
from dataclasses import dataclass, field

from app.services.analysis.schema import AnalysisResult, Line

OVERLAP = 6  # lines repeated at the start of the next part


def tokens(text: str) -> int:
    """A cautious estimate. Indian scripts need far more tokens per letter than English."""
    other = len(re.findall(r"[^\x00-\x7f]", text))
    return round((len(text) - other) / 3.6 + other * 1.1) + 1


def line_tokens(line: Line) -> int:
    return tokens(line.text) + tokens(line.english or "") + 10


def parts(lines: list[Line], budget: int) -> list[tuple[int, int]]:
    """Ranges of lines, each within the budget. One range when everything fits."""
    ranges, start = [], 0
    while start < len(lines):
        end, used = start, 0
        while end < len(lines) and (end == start or used + line_tokens(lines[end]) <= budget):
            used += line_tokens(lines[end])
            end += 1
        ranges.append((start, end))
        if end == len(lines):
            break
        start = max(start + 1, end - OVERLAP)
    return ranges


@dataclass
class Memory:
    """Finished parts of one conversation. Kept by whoever follows that conversation."""

    done: dict[tuple[int, int], AnalysisResult] = field(default_factory=dict)
