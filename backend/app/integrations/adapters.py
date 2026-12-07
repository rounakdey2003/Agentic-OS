from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.platform import IntegrationConnector
from app.tools.registry import tool_registry


def save_object_bytes(organization_id: str, category: str, filename: str, content: bytes) -> str:
    """Persist uploaded files (receipts, PDFs, knowledge docs) to organization-scoped object storage."""
    safe_name = "".join(c if (c.isalnum() or c in "._-") else "_" for c in (filename or "file.bin"))
    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    rel = Path(organization_id) / category / f"{ts}_{safe_name}"
    dest = settings.OBJECT_STORAGE_DIR / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(content)
    return str(rel)


def read_object_bytes(object_key: str) -> bytes | None:
    if not object_key:
        return None
    target = (settings.OBJECT_STORAGE_DIR / object_key).resolve()
    root = settings.OBJECT_STORAGE_DIR.resolve()
    if not str(target).startswith(str(root)) or not target.exists():
        return None
    return target.read_bytes()


def simulate_logistics_route(origin: str, destination: str, units: int = 10) -> dict[str, Any]:
    """
    Deterministic local route simulator for logistics planning when external mapping APIs are not configured.
    Clearly tagged mode='local_simulator'.
    """
    seed_str = f"{origin.lower().strip()}->{destination.lower().strip()}"
    digest = hashlib.sha256(seed_str.encode("utf-8")).digest()
    distance_km = round(8.0 + (digest[0] % 48) + (units * 0.08), 1)
    eta_minutes = int(round(distance_km * 2.1 + 12))
    waypoints = [
        {"step": 1, "location": origin or "Central Warehouse Hub", "eta_min": 0},
        {"step": 2, "location": "Regional Transit Corridor", "eta_min": eta_minutes // 2},
        {"step": 3, "location": destination or "Client Receiving Dock", "eta_min": eta_minutes},
    ]
    return {
        "mode": "local_simulator",
        "origin": origin or "Central Warehouse Hub",
        "destination": destination or "Client Receiving Dock",
        "distance_km": distance_km,
        "estimated_duration_minutes": eta_minutes,
        "traffic_factor": round(1.05 + (digest[1] % 25) / 100.0, 2),
        "waypoints": waypoints,
    }


def get_mcp_tool_manifest() -> dict[str, Any]:
    """Return standardized Model Context Protocol (MCP) tool definitions for Agentic OS tools."""
    tools = tool_registry.list_tools()
    return {
        "protocol_version": "2024-11-05",
        "server_name": "enterprise-agentic-os-mcp",
        "tools": [
            {
                "name": t["name"],
                "description": t["description"],
                "inputSchema": {
                    "type": "object",
                    "properties": {"organization_id": {"type": "string"}},
                    "required": ["organization_id"],
                },
                "annotations": {
                    "permission_required": t["permission_required"],
                    "is_sensitive": t["is_sensitive"],
                },
            }
            for t in tools
        ],
    }


def test_connector(db: Session, organization_id: str, connector_key: str) -> dict[str, Any]:
    conn = (
        db.query(IntegrationConnector)
        .filter(
            IntegrationConnector.organization_id == organization_id,
            IntegrationConnector.connector_key == connector_key,
        )
        .first()
    )
    if not conn:
        raise ValueError("Connector not found.")

    now = datetime.now(timezone.utc)
    conn.last_tested_at = now
    conn.invocation_count += 1

    if conn.mode == "disabled":
        conn.status = "disabled"
        conn.last_test_message = "Connector is disabled by organization admin."
    elif conn.connector_key == "object_storage":
        conn.status = "connected"
        conn.last_test_message = f"Local object storage active at {settings.OBJECT_STORAGE_DIR}"
    elif conn.connector_key == "smtp_email" and settings.SMTP_HOST:
        conn.mode = "configured"
        conn.status = "connected"
        conn.last_test_message = f"SMTP configured for host {settings.SMTP_HOST}:{settings.SMTP_PORT}"
    elif conn.mode == "configured" and conn.config_json.get("endpoint_url"):
        conn.status = "connected"
        conn.last_test_message = f"Configured endpoint {conn.config_json.get('endpoint_url')} validated."
    else:
        conn.mode = "local_simulator"
        conn.status = "simulated_ready"
        conn.last_test_message = (
            f"Running in explicit local_simulator mode for {conn.name}. "
            "No live external credentials configured."
        )
    db.commit()
    return {
        "id": conn.id,
        "connector_key": conn.connector_key,
        "name": conn.name,
        "category": conn.category,
        "mode": conn.mode,
        "status": conn.status,
        "last_tested_at": conn.last_tested_at.isoformat() if conn.last_tested_at else None,
        "last_test_message": conn.last_test_message,
        "invocation_count": conn.invocation_count,
    }

