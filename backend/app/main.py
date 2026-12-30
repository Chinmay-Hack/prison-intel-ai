"""FastAPI application entry point. Run with: uvicorn app.main:app --reload"""

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from starlette.formparsers import MultiPartParser

from app import models  # noqa: F401  (registers the tables)
from app.core import crypto
from app.core.config import get_settings
from app.db import create_schema
from app.routers import (
    alerts, audit_trail, auth, dashboard, facilities, findings, incidents, intelligence, live,
    officers, patterns, profile, recordings, reports, system, telephones, users,
)
from app.routers import settings as settings_router
from app.services import analysis, phone_door, pipeline, retention, two_phone
from app.services import live as live_sessions

logger = logging.getLogger("uvicorn.error")
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.audio_dir.mkdir(parents=True, exist_ok=True)
    crypto.cipher()  # without a valid key nothing may be stored, so do not start at all
    try:
        create_schema()
    except OperationalError:
        logger.error(
            "Cannot reach the database. Start it with: "
            "docker compose --env-file backend/.env up -d --wait"
        )
        raise
    pipeline.start()
    two_phone.recover()
    live_sessions.recover()
    phone_door.start()
    retention.start()
    if settings.run_worker and analysis.provider() != "rules":
        # Loads the model early, so the first conversation does not wait for it. Sends none.
        threading.Thread(target=analysis.check_connection, daemon=True).start()
    yield
    phone_door.stop()


app = FastAPI(
    title="Prison Intel AI",
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/api/docs",
    openapi_url=None if settings.is_production else "/api/openapi.json",
    redoc_url=None,
)

# Uploads stay in memory until they are encrypted. The default writes them to a temporary file.
MultiPartParser.spool_max_size = (settings.max_upload_mb + 1) * 1024 * 1024

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@app.middleware("http")
async def protect_requests(request: Request, call_next):
    # Cookies are sent across ports on localhost, so SameSite alone does not stop another
    # local site from posting here. Browsers always send Origin on such requests.
    origin = request.headers.get("origin")
    if request.method not in SAFE_METHODS and origin and origin not in settings.origins:
        return JSONResponse({"detail": "This origin is not allowed."}, status_code=403)

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    # The default handler echoes the submitted value, which could be a password.
    errors = [{"field": ".".join(map(str, e["loc"][1:])), "message": e["msg"]}
              for e in exc.errors()]
    return JSONResponse({"detail": "Some values are not valid.", "errors": errors}, 422)


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse({"detail": "Something went wrong on the server."}, 500)


for module in (
    auth, profile, users, dashboard, facilities, telephones, recordings, live, intelligence, alerts,
    incidents, officers, findings, patterns, reports, audit_trail, settings_router, system,
):
    app.include_router(module.router)
