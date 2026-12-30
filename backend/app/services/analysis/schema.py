"""What an analysis engine receives and must return.

Engines point at transcript lines by number. The server copies the quote and the times from
the transcript, so an engine cannot invent evidence.

Every passage an engine mentions ends up in one of three lists, and the list decides whether an
alert is raised: `findings` do, `unclear` and `considered` do not.
"""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

from app.models import Category, Priority


@dataclass(frozen=True)
class Line:
    number: int
    start: float
    end: float
    text: str
    english: str | None
    # Only a label such as "Speaker 1". Never an identity, and usually unknown.
    speaker: str | None = None


@dataclass(frozen=True)
class Reported:
    """A concern that already raised an alert earlier in the same conversation."""

    number: int
    category: Category
    lines: list[int]


# Used when an engine gives no advice of its own. Always about listening and checking, never
# about acting against a person.
REVIEW_ADVICE = {
    Category.THREATENING_STATEMENT:
        "Listen to the tone and to how the other person reacts, then check whether they feel safe.",
    Category.ABUSIVE_LANGUAGE:
        "Listen for whether this is one argument or repeated treatment of the same person.",
    Category.INTIMIDATION_COERCION:
        "Listen for what is being demanded, and check on the person under pressure in private.",
    Category.PLANNED_VIOLENCE:
        "Listen now for the place, the time and who may be in danger, then inform a senior officer.",
    Category.ESCAPE_DISCUSSION:
        "Listen for whether this is a wish or an arrangement with a time and a route.",
    Category.PROHIBITED_ACTIVITY:
        "Listen for what the item is, and check whether it is permitted before anything else.",
    Category.EMERGENCY_DISTRESS:
        "Listen now and make sure somebody has checked on the person.",
}


# What in the conversation points to a hidden meaning. Reasons to look closer, not evidence of
# anything by themselves. The order is the order in which they are shown.
Sign = Literal[
    "indirect_reference",  # a name or phrase seems to stand for something else
    "unusual_arrangement",  # a request, price, time or route that does not fit what is talked about
    "repeated_reference",  # an expression comes back and becomes clearer
    "contradiction",  # does not fit what was said earlier in this call
    "coordination",  # the two sides divide up tasks or agree on signals
    "veiled_pressure",  # a threat or pressure in polite or harmless words
]


class Finding(BaseModel):
    category: Category
    priority: Priority
    lines: list[int] = Field(description="Numbers of the transcript lines that are the evidence")
    reasoning: str = Field(
        description="One to three plain sentences: what in the conversation supports this"
    )
    uncertainties: list[str] = Field(
        description="What the transcript leaves open, including other readings"
    )
    recommended_review: str = Field(
        default="",
        description="One sentence: what the officer should listen for or check first. "
                    "Never an action against a person",
    )
    signs: list[Sign] = Field(
        default_factory=list,
        description="What points to a hidden meaning. Empty when it is said openly",
    )
    confidence: float | None = Field(
        default=None, description="Leave empty",  # only the local model rates itself
    )
    continues: int | None = Field(
        default=None,
        description="Number of the concern under 'already reported' that this is about, if any",
    )


class Unclear(BaseModel):
    category: Category
    lines: list[int] = Field(description="Numbers of the transcript lines in question")
    reason: str = Field(description="One sentence: what is missing before this can be judged")
    signs: list[Sign] = Field(default_factory=list, description="What points to a hidden meaning")


class Considered(BaseModel):
    lines: list[int] = Field(description="Numbers of the transcript lines that were weighed")
    reason: str = Field(description="One sentence: why the context makes this no concern")


class AnalysisResult(BaseModel):
    summary: str = Field(description="One or two neutral sentences about the conversation")
    findings: list[Finding] = Field(description="Empty when nothing needs human review")
    considered: list[Considered] = Field(
        description="Strong or suspicious wording that was weighed and not reported"
    )
    unclear: list[Unclear] = Field(
        default_factory=list,
        description="Passages that might be a concern, where the evidence is not enough to say",
    )


class AnalysisUnavailable(Exception):
    """The engine could not answer. The message is safe to show to an officer."""
