"""Whose turn it is on the graphics card.

One card serves every call, so work that arrives together has to wait. This queue makes the wait
fair and visible: live calls go before uploaded recordings, a call in which an emergency phrase
was heard goes first, and everybody else is served in the order they came. Nothing is dropped.
"""

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

EMERGENCY, LIVE, RECORDED = 0, 1, 2


@dataclass(frozen=True)
class Caller:
    label: str
    rank: int = RECORDED
    changed: Callable[[], None] = lambda: None  # told when it starts and stops waiting


_caller: ContextVar[Caller] = ContextVar("gpu_caller", default=Caller("recording"))


@contextmanager
def on_behalf_of(caller: Caller) -> Iterator[None]:
    token = _caller.set(caller)
    try:
        yield
    finally:
        _caller.reset(token)


class Queue:
    def __init__(self) -> None:
        self._ready = threading.Condition()
        self._waiting: list[tuple[int, int, str]] = []  # rank, ticket, label
        self._tickets = 0
        self._holder: int | None = None  # the thread at work, which may enter again
        self._depth = 0
        self._since: dict[int, float] = {}  # ticket: when it began to wait

    def load(self) -> dict:
        """How many callers wait, whether somebody is served, and the longest wait so far."""
        with self._ready:
            now = time.monotonic()
            return {
                "waiting": len(self._waiting), "busy": self._holder is not None,
                "longest_wait_seconds": round(
                    max((now - at for at in self._since.values()), default=0.0), 1),
            }

    def position(self, label: str) -> int | None:
        """1 is next. None means this caller is not waiting."""
        with self._ready:
            order = sorted(self._waiting)
        return next((n for n, item in enumerate(order, start=1) if item[2] == label), None)

    @contextmanager
    def turn(self) -> Iterator[None]:
        me, caller, waited = threading.get_ident(), _caller.get(), False
        with self._ready:
            if self._holder == me:
                self._depth += 1
            else:
                self._tickets += 1
                place = (caller.rank, self._tickets, caller.label)
                self._waiting.append(place)
                self._since[place[1]] = time.monotonic()
                try:
                    while self._holder is not None or min(self._waiting) != place:
                        if not waited:
                            waited = True
                            caller.changed()
                        self._ready.wait()
                finally:
                    self._waiting.remove(place)
                    del self._since[place[1]]
                self._holder, self._depth = me, 1
        if waited:
            caller.changed()
        try:
            yield
        finally:
            with self._ready:
                self._depth -= 1
                if not self._depth:
                    self._holder = None
                    self._ready.notify_all()


speech = Queue()
language = Queue()
