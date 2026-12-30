"""Officer accounts, for administrators only."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.core.permissions import ROLE_DEFINITIONS, Permission
from app.db import utcnow
from app.deps import DbSession, require
from app.models import Alert, AlertStatus, User
from app.routers.alerts import officer_step
from app.schemas import AccountOut, AccountPassword, AccountRequest, NewAccount, RoleOut
from app.services import users

router = APIRouter(prefix="/api/users", tags=["users"])

Admin = Annotated[User, Depends(require(Permission.USERS_MANAGE))]


def _accounts(db: DbSession, *only: int) -> list[AccountOut]:
    now = utcnow()
    open_work = dict(db.execute(
        select(Alert.assigned_to_id, func.count()).where(Alert.status != AlertStatus.RESOLVED)
        .group_by(Alert.assigned_to_id)
    ).all())
    statement = select(User).options(selectinload(User.facilities)).order_by(User.full_name)
    if only:
        statement = statement.where(User.id.in_(only))
    return [
        AccountOut(
            id=user.id, username=user.username, full_name=user.full_name, role=user.role.name,
            role_label=user.role.label, designation=user.designation or "",
            is_active=user.is_active, is_demo=user.is_demo,
            is_locked=bool(user.locked_until and user.locked_until > now),
            must_change_password=bool(user.must_change_password),
            all_facilities=bool(user.all_facilities),
            facility_codes=[facility.code for facility in user.facilities],
            open_alerts=open_work.get(user.id, 0), created_at=user.created_at,
            last_login_at=user.last_login_at,
        )
        for user in db.scalars(statement.execution_options(populate_existing=True))
    ]


def _confirmed(body: AccountPassword | NewAccount) -> str:
    password = body.password.get_secret_value()
    if password != body.confirm_password.get_secret_value():
        raise HTTPException(422, "The two passwords are not the same.")
    return password


@router.get("", response_model=list[AccountOut])
def list_accounts(db: DbSession, _: Admin):
    return _accounts(db)


@router.get("/roles", response_model=list[RoleOut])
def list_roles(_: Admin):
    """What each role may do, straight from the rules the server enforces."""
    return [RoleOut(name=name, label=role["label"], description=role["description"],
                    permissions=sorted(role["permissions"]))
            for name, role in ROLE_DEFINITIONS.items()]


@router.post("", response_model=AccountOut, status_code=201)
def create_account(body: NewAccount, request: Request, db: DbSession, user: Admin):
    password = _confirmed(body)
    with officer_step(db, request, user, "user", body.username):
        account = users.create(
            db, request, user, password=password,
            **body.model_dump(exclude={"password", "confirm_password"}))
    return _accounts(db, account.id)[0]


@router.patch("/{user_id}", response_model=AccountOut)
def change_account(user_id: int, body: AccountRequest, request: Request, db: DbSession,
                   user: Admin):
    """Name, role and facilities. A new role or facility ends the person's sessions."""
    with officer_step(db, request, user, "user", str(user_id)):
        account = users.hold(db, user, user_id)
        users.change(db, request, user, account, **body.model_dump())
    return _accounts(db, user_id)[0]


@router.post("/{user_id}/deactivate", response_model=AccountOut)
def deactivate(user_id: int, request: Request, db: DbSession, user: Admin):
    with officer_step(db, request, user, "user", str(user_id)):
        users.set_active(db, request, user, users.hold(db, user, user_id), False)
    return _accounts(db, user_id)[0]


@router.post("/{user_id}/activate", response_model=AccountOut)
def activate(user_id: int, request: Request, db: DbSession, user: Admin):
    with officer_step(db, request, user, "user", str(user_id)):
        users.set_active(db, request, user, users.hold(db, user, user_id), True)
    return _accounts(db, user_id)[0]


@router.post("/{user_id}/password", response_model=AccountOut)
def set_password(user_id: int, body: AccountPassword, request: Request, db: DbSession,
                 user: Admin):
    """The person has to choose their own password at the next sign-in."""
    password = _confirmed(body)
    with officer_step(db, request, user, "user", str(user_id)):
        users.set_password(db, request, user, users.hold(db, user, user_id), password)
    return _accounts(db, user_id)[0]
