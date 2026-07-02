"""Remove runtime data (DB, logs, temp Chrome profiles) and reinitialize schema."""

from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

from app.config import settings
from app.db.repository import init_db

ROOT = Path(__file__).resolve().parents[2]


def _remove_path(path: Path) -> bool:
    if not path.exists():
        return False
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)
    return True


def _wipe_sqlite(db_path: Path) -> None:
    if not db_path.exists():
        return
    conn = sqlite3.connect(db_path)
    conn.isolation_level = None
    try:
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        conn.execute("PRAGMA foreign_keys = OFF")
        for (table,) in tables:
            conn.execute(f'DELETE FROM "{table}"')
        conn.execute("VACUUM")
    finally:
        conn.close()


def main() -> None:
    removed: list[str] = []

    db_paths = [
        settings.db_path,
        ROOT / "data" / "seo.db",
    ]
    for db_path in db_paths:
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(db_path) + suffix) if suffix else db_path
            if not p.exists():
                continue
            try:
                if _remove_path(p):
                    removed.append(str(p.relative_to(ROOT)))
            except PermissionError:
                if p.suffix in ("", ".db") or p.name.endswith(".db"):
                    _wipe_sqlite(p)
                    removed.append(f"{p.relative_to(ROOT)} (wiped tables)")

    log_files = [
        ROOT / "error.log",
        ROOT / "server.log",
        ROOT / "test_err.log",
    ]
    for log_file in log_files:
        if log_file.exists() and _remove_path(log_file):
            removed.append(str(log_file.relative_to(ROOT)))

    profiles_dir = settings.chrome_profiles_path
    if profiles_dir.exists():
        for child in profiles_dir.iterdir():
            if _remove_path(child):
                removed.append(str(child.relative_to(ROOT)))

    init_db()

    print("Removed / reset:")
    for item in removed:
        print(f"  - {item}")
    print(f"Fresh database ready: {settings.db_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
