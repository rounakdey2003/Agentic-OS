from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from sqlalchemy.orm import Session

from app.models.business import Employee
from app.models.operations import EmployeeAssignment, OperationalTask


def evaluate_workforce_allocation(
    db: Session,
    organization_id: str,
    departments: list[str] | None = None,
    needed_count: int = 4,
    workload_increment: float = 15.0,
    max_cap_pct: float = 85.0,
) -> dict[str, Any]:
    q = db.query(Employee).filter(
        Employee.organization_id == organization_id,
        Employee.deleted_at.is_(None),
        Employee.availability_status == "available",
        Employee.attendance_status == "present",
    )
    employees = q.all()
    if departments:
        dept_set = {d.lower() for d in departments}
        preferred = [e for e in employees if e.department.lower() in dept_set]
        others = [e for e in employees if e.department.lower() not in dept_set]
        candidates = sorted(preferred, key=lambda e: e.current_workload_pct) + sorted(
            others, key=lambda e: e.current_workload_pct
        )
    else:
        candidates = sorted(employees, key=lambda e: e.current_workload_pct)

    selected: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    for emp in candidates:
        if len(selected) >= needed_count:
            break
        projected = emp.current_workload_pct + workload_increment
        if projected > max_cap_pct:
            conflicts.append(
                {
                    "employee_id": emp.id,
                    "full_name": emp.full_name,
                    "current_workload_pct": emp.current_workload_pct,
                    "projected_workload_pct": projected,
                    "reason": f"Exceeds max workload cap ({max_cap_pct}%).",
                }
            )
            continue
        selected.append(
            {
                "employee_id": emp.id,
                "employee_code": emp.employee_code,
                "full_name": emp.full_name,
                "department": emp.department,
                "role_title": emp.role_title,
                "current_workload_pct": emp.current_workload_pct,
                "projected_workload_pct": round(projected, 1),
                "workload_increment": workload_increment,
            }
        )

    return {
        "needed_count": needed_count,
        "selected_count": len(selected),
        "sufficient": len(selected) >= min(needed_count, 2),
        "selected": selected,
        "conflicts": conflicts,
    }


def persist_employee_allocations(
    db: Session,
    organization_id: str,
    selected: list[dict[str, Any]],
    assigned_date: datetime | None = None,
    workflow_id: str | None = None,
) -> list[EmployeeAssignment]:
    when = assigned_date or datetime.now(timezone.utc)
    created: list[EmployeeAssignment] = []
    for item in selected:
        emp = db.query(Employee).filter(Employee.id == item["employee_id"]).first()
        if not emp:
            continue
        inc = float(item.get("workload_increment", 15.0))
        emp.current_workload_pct = min(100.0, round(emp.current_workload_pct + inc, 1))
        ea = EmployeeAssignment(
            organization_id=organization_id,
            employee_id=emp.id,
            origin_workflow_id=workflow_id,
            role_in_operation=item.get("role_title") or "Operation Coordinator",
            workload_pct=inc,
            assigned_date=when,
            status="assigned",
        )
        db.add(ea)
        db.add(
            OperationalTask(
                organization_id=organization_id,
                title=f"{item.get('role_title', 'Dispatch')} — Automated Workflow Execution",
                department=emp.department,
                assigned_employee_id=emp.id,
                origin_workflow_id=workflow_id,
                priority="high",
                status="assigned",
                due_at=when,
            )
        )
        created.append(ea)
    db.flush()
    return created

