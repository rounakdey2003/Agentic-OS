from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from sqlalchemy.orm import Session

from app.models.operations import Schedule


def check_schedule_conflicts(
    db: Session,
    organization_id: str,
    resource_id: str | None,
    start_time: datetime,
    end_time: datetime,
) -> list[Schedule]:
    if not resource_id:
        return []
    return (
        db.query(Schedule)
        .filter(
            Schedule.organization_id == organization_id,
            Schedule.deleted_at.is_(None),
            Schedule.resource_id == resource_id,
            Schedule.status != "cancelled",
            Schedule.start_time < end_time,
            Schedule.end_time > start_time,
        )
        .all()
    )


def create_schedule_entry(
    db: Session,
    organization_id: str,
    title: str,
    schedule_type: str,
    start_time: datetime,
    end_time: datetime,
    resource_type: str = "delivery",
    resource_id: str | None = None,
    location: str = "",
    workflow_id: str | None = None,
    metadata_json: dict[str, Any] | None = None,
    auto_shift_on_conflict: bool = True,
) -> tuple[Schedule, bool]:
    conflicts = check_schedule_conflicts(db, organization_id, resource_id, start_time, end_time)
    shifted = False
    actual_start, actual_end = start_time, end_time
    if conflicts and auto_shift_on_conflict:
        latest_end = max(c.end_time for c in conflicts)
        duration = end_time - start_time
        actual_start = latest_end + timedelta(minutes=15)
        actual_end = actual_start + duration
        shifted = True
    elif conflicts:
        raise ValueError(f"Schedule conflict detected for resource {resource_id}.")

    sched = Schedule(
        organization_id=organization_id,
        title=title,
        schedule_type=schedule_type,
        resource_type=resource_type,
        resource_id=resource_id,
        origin_workflow_id=workflow_id,
        start_time=actual_start,
        end_time=actual_end,
        location=location,
        status="scheduled",
        metadata_json=metadata_json or {},
    )
    db.add(sched)
    db.flush()
    return sched, shifted

