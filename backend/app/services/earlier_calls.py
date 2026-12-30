"""Expressions from an alert that were also used in earlier calls of the same telephone.

For an officer to read, not for the AI model: prison telephones are shared, so an earlier call may
have been made by somebody else, and using the same words connects nobody. The comparison is plain
word matching and says nothing about what was meant.
"""

from collections import Counter
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Alert, Recording, User
from app.services import scope
from app.services.analysis.evidence import plain

LOOK_BACK = 60  # earlier calls that are compared
SHOWN = 5
SHARED_WORDS = 2  # fewer than this within a passage is chance
PASSAGE = 2  # lines read together
STEM = 5  # Kannada and Hindi change the end of a word, so only its start is compared
SHORTEST = 5  # signs count as letters, so this is about three written Kannada characters


@dataclass(frozen=True)
class Echo:
    recording: Recording
    lines: list[int]
    words: list[str]


def _stems(text: str) -> dict[str, str]:
    return {word[:STEM]: word for word in plain(text).split() if len(word) >= SHORTEST}


def find(db: Session, user: User, alert: Alert) -> tuple[list[Echo], int]:
    """Passages in earlier calls, and how many calls were compared."""
    recording = alert.recording
    if recording.telephone_id is None or not alert.evidence_lines:
        return [], 0
    earlier = db.scalars(
        select(Recording).where(
            scope.recordings(user), Recording.telephone_id == recording.telephone_id,
            Recording.id != recording.id, Recording.recorded_at <= recording.recorded_at,
            Recording.content_deleted_at.is_(None),
        ).order_by(Recording.recorded_at.desc(), Recording.id.desc()).limit(LOOK_BACK)
        .options(selectinload(Recording.segments), selectinload(Recording.alerts))
    ).all()
    # Words that many calls contain, such as greetings, say nothing.
    spread = Counter(
        stem for call in earlier
        for stem in {s for line in call.segments for s in _stems(line.text)}
    )
    common = max(3, len(earlier) // 5)
    wanted = {stem for stem in _stems(alert.evidence) if spread[stem] <= common}
    echoes = []
    for call in earlier:
        best: tuple[int, list[int], list[str]] = (0, [], [])
        for i in range(len(call.segments)):
            window = call.segments[i:i + PASSAGE]
            said = _stems(" ".join(line.text for line in window))
            shared = sorted(wanted & said.keys())
            if len(shared) > best[0]:
                lines = [line.position for line in window if wanted & _stems(line.text).keys()]
                best = (len(shared), lines, [said[stem] for stem in shared])
        if best[0] >= SHARED_WORDS:
            echoes.append(Echo(call, best[1], best[2]))
    return echoes[:SHOWN], len(earlier)
