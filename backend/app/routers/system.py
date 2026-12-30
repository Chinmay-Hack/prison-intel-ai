"""Liveness probe and detailed component health."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.permissions import Permission
from app.deps import CurrentUser, DbSession, can, require
from app.models import User
from app.schemas import ComputerLoad, SystemHealth
from app.services import load
from app.services.health import check_system

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def liveness() -> dict[str, str]:
    """Public, and deliberately says nothing about the internals."""
    return {"status": "ok"}


@router.get("/system/health", response_model=SystemHealth)
def system_health(db: DbSession, user: CurrentUser):
    """Which parts work. The technical details are filled in for administrators only."""
    health = check_system(db)
    if not can(user, Permission.SETTINGS_MANAGE):
        for part in health.components:
            part.detail, part.latency_ms = "", None
    return health


@router.get("/system/load", response_model=ComputerLoad)
def computer_load(_: Annotated[User, Depends(require(Permission.SETTINGS_MANAGE))]):
    """Use of the graphics card and memory of this computer."""
    return ComputerLoad(**load.graphics_card(), **load.memory())
