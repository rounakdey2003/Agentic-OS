from __future__ import annotations

from datetime import datetime
from typing import Any
from sqlalchemy.orm import Session

from app.models.business import Driver, Vehicle
from app.models.operations import VehicleAssignment


def evaluate_fleet_capacity(
    db: Session,
    organization_id: str,
    required_units: int,
    city: str | None = None,
    window_start: datetime | None = None,
    window_end: datetime | None = None,
) -> dict[str, Any]:
    vq = db.query(Vehicle).filter(
        Vehicle.organization_id == organization_id,
        Vehicle.deleted_at.is_(None),
        Vehicle.status == "available",
    )
    if city:
        city_matches = vq.filter(Vehicle.home_city.ilike(f"%{city}%")).all()
        vehicles = city_matches if city_matches else vq.all()
    else:
        vehicles = vq.all()

    drivers = (
        db.query(Driver)
        .filter(
            Driver.organization_id == organization_id,
            Driver.deleted_at.is_(None),
            Driver.status == "available",
        )
        .all()
    )

    # Filter out conflicting assignments if a time window is specified
    busy_vehicle_ids: set[str] = set()
    busy_driver_ids: set[str] = set()
    if window_start and window_end:
        existing = (
            db.query(VehicleAssignment)
            .filter(
                VehicleAssignment.organization_id == organization_id,
                VehicleAssignment.status.in_(["assigned", "in_transit"]),
                VehicleAssignment.start_time < window_end,
                VehicleAssignment.end_time > window_start,
            )
            .all()
        )
        for ea in existing:
            busy_vehicle_ids.add(ea.vehicle_id)
            if ea.driver_id:
                busy_driver_ids.add(ea.driver_id)

    free_vehicles = [v for v in vehicles if v.id not in busy_vehicle_ids]
    free_vehicles.sort(key=lambda v: v.capacity_units, reverse=True)
    free_drivers = [d for d in drivers if d.id not in busy_driver_ids]
    driver_by_vehicle = {d.assigned_vehicle_id: d for d in free_drivers if d.assigned_vehicle_id}
    unpaired_drivers = [d for d in free_drivers if not d.assigned_vehicle_id]

    allocations: list[dict[str, Any]] = []
    remaining = required_units
    used_driver_ids: set[str] = set()

    for idx, veh in enumerate(free_vehicles):
        if remaining <= 0:
            break
        drv = driver_by_vehicle.get(veh.id)
        if not drv or drv.id in used_driver_ids:
            drv = next((d for d in free_drivers if d.id not in used_driver_ids), None)
        if not drv:
            continue
        used_driver_ids.add(drv.id)
        take = min(remaining, veh.capacity_units)
        est_dist = 28.0 + idx * 7.5
        est_cost = round(est_dist * veh.cost_per_km + 350.0, 2)
        allocations.append(
            {
                "vehicle_id": veh.id,
                "registration_no": veh.registration_no,
                "vehicle_name": veh.name,
                "vehicle_type": veh.vehicle_type,
                "capacity_units": veh.capacity_units,
                "allocated_units": take,
                "driver_id": drv.id,
                "driver_name": drv.full_name,
                "driver_phone": drv.phone,
                "estimated_distance_km": est_dist,
                "estimated_cost": est_cost,
                "trip_wave": 1,
            }
        )
        remaining -= take

    # If single-wave capacity wasn't enough, propose wave-2 multi-trip replanning instead of inventing vehicles!
    replan_needed = remaining > 0
    wave2_proposals: list[dict[str, Any]] = []
    if replan_needed and allocations:
        rem_wave2 = remaining
        for item in allocations:
            if rem_wave2 <= 0:
                break
            take2 = min(rem_wave2, item["capacity_units"])
            wave2_proposals.append(
                {
                    **item,
                    "allocated_units": take2,
                    "trip_wave": 2,
                    "note": "Second-wave trip replanning proposed due to single-wave capacity constraint.",
                }
            )
            rem_wave2 -= take2

    total_single_wave_capacity = sum(v.capacity_units for v in free_vehicles)
    total_estimated_cost = round(sum(a["estimated_cost"] for a in allocations), 2)

    return {
        "required_units": required_units,
        "available_vehicles_count": len(free_vehicles),
        "available_drivers_count": len(free_drivers),
        "single_wave_capacity": total_single_wave_capacity,
        "sufficient_single_wave": not replan_needed,
        "unallocated_after_wave1": remaining,
        "allocations": allocations,
        "replan_proposals": wave2_proposals,
        "estimated_transport_cost": total_estimated_cost,
    }


def persist_vehicle_assignments(
    db: Session,
    organization_id: str,
    allocations: list[dict[str, Any]],
    start_time: datetime,
    end_time: datetime,
    workflow_id: str | None = None,
) -> list[VehicleAssignment]:
    created: list[VehicleAssignment] = []
    for idx, alloc in enumerate(allocations):
        va = VehicleAssignment(
            organization_id=organization_id,
            vehicle_id=alloc["vehicle_id"],
            driver_id=alloc.get("driver_id"),
            origin_workflow_id=workflow_id,
            route_name=alloc.get("route_name") or f"Delivery Route Cluster #{idx + 1}",
            allocated_units=alloc["allocated_units"],
            estimated_distance_km=alloc.get("estimated_distance_km", 28.0),
            estimated_cost=alloc.get("estimated_cost", 0.0),
            start_time=start_time,
            end_time=end_time,
            status="assigned",
        )
        db.add(va)
        veh = db.query(Vehicle).filter(Vehicle.id == alloc["vehicle_id"]).first()
        if veh:
            veh.status = "assigned"
        if alloc.get("driver_id"):
            drv = db.query(Driver).filter(Driver.id == alloc["driver_id"]).first()
            if drv:
                drv.status = "assigned"
        created.append(va)
    db.flush()
    return created

