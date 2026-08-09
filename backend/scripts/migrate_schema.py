"""Manage the local SQLite schema backup/rollback boundary.

The application applies forward migrations during startup. Before a schema
upgrade, create a backup with this command while the app is stopped:

    python scripts/migrate_schema.py --backup
    python scripts/migrate_schema.py --rollback --yes
"""

from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import settings


def database_path() -> Path:
    return settings.data_dir / "data" / "app.db"


def backup_path(db_path: Path) -> Path:
    return db_path.with_suffix(db_path.suffix + ".pre-migration.bak")


def create_backup(db_path: Path, destination: Path) -> None:
    if not db_path.exists():
        raise SystemExit(f"database not found: {db_path}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(db_path)
    target = sqlite3.connect(destination)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()


def rollback(db_path: Path, source: Path, *, confirmed: bool) -> None:
    if not confirmed:
        raise SystemExit("rollback requires --yes; stop the app before restoring the backup")
    if not source.exists():
        raise SystemExit(f"backup not found: {source}")
    shutil.copy2(source, db_path)
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{db_path}{suffix}")
        if sidecar.exists():
            sidecar.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description="Backup or rollback the Cortex SQLite database")
    parser.add_argument("--backup", action="store_true")
    parser.add_argument("--rollback", action="store_true")
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args()
    if args.backup == args.rollback:
        parser.error("choose exactly one of --backup or --rollback")

    db_path = database_path()
    snapshot = backup_path(db_path)
    if args.backup:
        create_backup(db_path, snapshot)
        print(f"backup created: {snapshot}")
    else:
        rollback(db_path, snapshot, confirmed=args.yes)
        print(f"database restored from: {snapshot}")


if __name__ == "__main__":
    main()
