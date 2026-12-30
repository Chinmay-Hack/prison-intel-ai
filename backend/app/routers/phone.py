"""Everything a phone that joins a call can reach. It runs as an app of its own: phone_door.py.

The officer's screen shows one QR code for each side of the call. The page trades the token in it for
a key that only this one phone has. Every other request needs that key.
"""

import asyncio
import json
import math
import time
from collections import deque
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app.db import SessionLocal
from app.models import Side
from app.services import audit, two_phone
from app.services.two_phone import Unwelcome

PAGE = Path(__file__).resolve().parents[1] / "phone_page"
FILES = {"": "text/html", "prison": "text/html", "visitor": "text/html", "phone.js": "text/javascript", "capture.js": "text/javascript",
         "phone.css": "text/css"}
MAX_PIECES_BYTES = 1_000_000  # ten seconds of the best sound a phone sends
MAX_JSON_BYTES = 40_000
WAIT_SECONDS = 10.0
TRIES, TRIES_SECONDS = 20, 60.0

door = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
_wrong: dict[str, deque] = {}


@door.middleware("http")
async def protect(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method == "POST":
        # Only the page itself may use this, never another site that is open on the phone.
        if origin and origin != f"https://{request.headers.get('host')}":
            return JSONResponse({"detail": "This origin is not allowed."}, 403)
        limit = MAX_PIECES_BYTES if request.url.path == "/call/sound" else MAX_JSON_BYTES
        try:
            size = int(request.headers.get("content-length", ""))
        except ValueError:
            return JSONResponse({"detail": "The size is missing."}, 411)
        if not 0 <= size <= limit:
            return JSONResponse({"detail": "Too much at once."}, 413)
    response = await call_next(request)
    response.headers.update({
        "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
                                   "connect-src 'self'; media-src blob: mediastream:; "
                                   "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
        "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
        "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
    })
    return response


@door.exception_handler(Unwelcome)
async def unwelcome(_: Request, error: Unwelcome):
    return JSONResponse({"detail": error.message}, error.status)


@door.exception_handler(RequestValidationError)
async def not_valid(_: Request, __: RequestValidationError):
    return JSONResponse({"detail": "This request is not valid."}, 422)  # never echoes a secret


def _limit(wrong: dict[str, deque], who: str, most: int) -> None:
    """Slows down whoever tries tokens or keys that do not exist."""
    now = time.monotonic()
    for one, old in list(wrong.items()):
        if now - old[-1] > TRIES_SECONDS:
            wrong.pop(one, None)
    if sum(now - at <= TRIES_SECONDS for at in list(wrong.get(who, ()))) >= most:
        raise HTTPException(429, "Too many attempts. Wait a minute.")


def _address(request: Request) -> str:
    return request.client.host if request.client else ""


def _missed(wrong: dict[str, deque], who: str) -> None:
    wrong.setdefault(who, deque(maxlen=TRIES)).append(time.monotonic())


Place = tuple[two_phone.PhoneCall, two_phone.Phone]


def _holder(request: Request, x_call_key: Annotated[str, Header(max_length=100)] = "") -> Place:
    _limit(_wrong, _address(request), TRIES)
    try:
        return two_phone.by_key(x_call_key)
    except Unwelcome:
        _missed(_wrong, _address(request))
        raise


Holder = Annotated[Place, Depends(_holder)]


class Entry(BaseModel):
    side: Literal[Side.PRISON, Side.VISITOR]
    token: str = Field(pattern=r"^[A-Za-z0-9_-]{22}$")


def _with_token(request: Request, body: Entry, action: str, use):
    who = _address(request)
    _limit(_wrong, who, TRIES)
    try:
        return use(body.side, body.token)
    except Unwelcome:
        _missed(_wrong, who)
        with SessionLocal() as db:  # the token itself is never written down
            audit.record(db, request, action, entity_type="live",
                         detail={"side": body.side.value}, success=False)
            db.commit()
        raise


def _place(call: two_phone.PhoneCall, phone: two_phone.Phone) -> dict:
    """Visitors are not told which telephone of the prison they reached."""
    return {"side": phone.side,
            "telephone": call.telephone_code if phone.side == Side.PRISON else None}


@door.post("/call/open")
def open_page(body: Entry, request: Request):
    """Somebody scanned a QR code. It takes no place: that happens with Start Call."""
    call, phone = _with_token(request, body, "live.qr_opened", two_phone.by_token)
    with SessionLocal() as db:
        audit.record(db, request, "live.qr_opened", entity_type="live", entity_id=call.code,
                     detail={"side": phone.side.value})
        db.commit()
    return _place(call, phone)


@door.post("/call/join")
def join(body: Entry, request: Request):
    key, call, phone = _with_token(
        request, body, "live.join_refused",
        lambda side, token: two_phone.claim(side, token, request))
    return {"key": key, **_place(call, phone)}


@door.post("/call/ready")
def ready(holder: Holder):
    call, phone = holder
    if call.over:
        raise Unwelcome(410, "This call has ended.")
    call.get_ready(phone.side)
    return {"ok": True}


class Report(BaseModel):
    link: Literal["new", "connecting", "connected", "failed"]
    dropped_seconds: float = Field(ge=0, le=100_000, allow_inf_nan=False)


@door.post("/call/state")
def state(body: Report, holder: Holder):
    """Asked every two seconds. The answer also sets the phone's clock to the call's clock."""
    call, phone = holder
    call.report(phone.side, body.link, body.dropped_seconds)
    return {**_place(call, phone), "seconds": call.seconds, "over": call.over,
            "other": call.other(phone.side).state()}


class Signal(BaseModel):
    type: Literal["offer", "answer", "candidate"]
    round: int
    data: dict | None


@door.post("/call/signal")
def signal(body: Signal, holder: Holder):
    call, phone = holder
    if len(json.dumps(body.data)) > MAX_JSON_BYTES:
        raise Unwelcome(413, "Too much at once.")
    call.pass_on(phone.side, body.type, body.data, body.round)
    return {"ok": True}


@door.get("/call/events")
async def events(holder: Holder, after: Annotated[int, Query(ge=0)] = 0):
    """Messages for this phone, as soon as there are any."""
    _, phone = holder
    key, until = phone.key_hash, time.monotonic() + WAIT_SECONDS
    while True:
        if phone.key_hash != key:  # the officer gave this place to another phone
            raise Unwelcome(401, two_phone.NOT_VALID)
        news = [item for item in list(phone.mail) if item["id"] > after]
        if news or time.monotonic() > until:
            return {"events": news}
        await asyncio.sleep(0.05)


@door.post("/call/sound")
async def sound(
    request: Request, holder: Holder, number: Annotated[int, Query(ge=0)],
    start: float, rate: Annotated[int, Query(ge=8_000, le=96_000)],
):
    call, phone = holder
    raw = await request.body()
    if len(raw) % 2 or not math.isfinite(start):
        raise Unwelcome(422, "This is not sound.")
    await run_in_threadpool(call.hear, phone.side, number, start, rate, raw)
    return {"ok": True}


@door.post("/call/leave")
def leave(holder: Holder):
    call, _ = holder
    call.end("hung_up")
    return {"ok": True}


@door.get("/")
@door.get("/{name}")
def page(name: str = ""):
    if name not in FILES:
        raise HTTPException(404, "Not found")
    return FileResponse(PAGE / (name if "." in name else "index.html"), media_type=FILES[name])
