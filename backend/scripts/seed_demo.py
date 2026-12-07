#!/usr/bin/env python3
"""Seed a complete Enterprise Agentic AI OS demo organization and datasets."""
from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base, SessionLocal, engine, ensure_sqlite_column_migrations, init_pgvector_if_postgres  # noqa: E402
from app.core.demo_seed import seed_demo_cli  # noqa: E402
import app.models  # noqa: F401, E402


def main() -> None:
    init_pgvector_if_postgres()
    Base.metadata.create_all(bind=engine)
    ensure_sqlite_column_migrations()
    db = SessionLocal()
    try:
        result = seed_demo_cli(db)
        print(json.dumps({"seeded": True, **result}, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
