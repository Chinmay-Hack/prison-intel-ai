"""Reports over a period, on screen and as CSV files. They never contain conversation text."""

import csv
import io
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from app.core.permissions import Permission
from app.deps import DbSession, Filters, can, require
from app.models import User
from app.routers.alerts import _csv_safe
from app.schemas import Report
from app.services import audit, reports

router = APIRouter(prefix="/api/reports", tags=["reports"])

Reader = Annotated[User, Depends(require(Permission.REPORTS_VIEW))]
Section = Literal[
    "telephones", "blocks", "categories", "pending", "incidents", "officers", "monitoring"
]


@router.get("", response_model=Report)
def read_report(db: DbSession, user: Reader, filters: Filters):
    return reports.build(db, filters, can(user, Permission.TRANSCRIPTS_VIEW),
                         can(user, Permission.PERFORMANCE_VIEW))


def _cells(row: BaseModel) -> dict:
    cells = {}
    for key, value in row.model_dump(mode="json").items():
        if isinstance(value, dict):
            cells |= {f"{key.removeprefix('by_')}_{name}": count for name, count in value.items()}
        else:
            cells[key] = "; ".join(map(str, value)) if isinstance(value, list) else value
    return cells


@router.get("/{section}.csv")
def export_section(
    section: Section, request: Request, db: DbSession, user: Reader, filters: Filters
):
    """Titles are left out on purpose: exported files leave the access controls."""
    if section == "officers" and not can(user, Permission.PERFORMANCE_VIEW):
        raise HTTPException(403, "Your role does not have access to this.")
    rows = [_cells(row) for row in getattr(reports.build(db, filters, show_text=False), section)]
    buffer = io.StringIO()
    if rows:
        names = [name for name in rows[0] if name != "title"]
        writer = csv.writer(buffer)
        writer.writerow(name.replace("_", " ").capitalize() for name in names)
        writer.writerows([_csv_safe(row[name]) for name in names] for row in rows)
    else:
        buffer.write("No records in this period\n")
    audit.record(db, request, "report.exported", user_id=user.id, entity_type="report",
                 entity_id=section,
                 detail={"rows": len(rows), "start": str(filters.start), "end": str(filters.end)})
    db.commit()
    return Response(
        "\ufeff" + buffer.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition":
                 f'attachment; filename="{section}_{filters.start}_{filters.end}.csv"'},
    )
