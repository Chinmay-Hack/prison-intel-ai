"""The lowest priority an alert of each category gets, set by an administrator.

It can only raise what the analysis said. A category cannot be switched off, because a warning must
never disappear without anybody noticing.
"""

from sqlalchemy.orm import Session

from app.models import AppSetting, Category, Priority

KEY = "categories"
_RANKS = list(Priority)


def current(db: Session) -> dict[str, str]:
    stored = db.get(AppSetting, KEY)
    return {category.value: Priority.LOW.value for category in Category} | (
        stored.value if stored else {})


def at_least(db: Session, category: Category, priority: Priority) -> Priority:
    return max(Priority(current(db)[category.value]), Priority(priority), key=_RANKS.index)
