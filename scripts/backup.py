from __future__ import annotations

import shutil
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "portal.db"
UPLOAD_DIR = DATA_DIR / "uploads"
BACKUP_DIR = DATA_DIR / "backups"
ENV_PATH = ROOT / "backend" / ".env"
KEEP_DAYS = 30


def main() -> None:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = BACKUP_DIR / f"rpa-portal-{stamp}.zip"
    temp_db = BACKUP_DIR / f".portal-{stamp}.db"

    if not DB_PATH.exists():
        raise SystemExit(f"数据库不存在：{DB_PATH}")

    source = sqlite3.connect(DB_PATH)
    destination = sqlite3.connect(temp_db)
    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()

    try:
        with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(temp_db, "portal.db")
            if ENV_PATH.exists():
                archive.write(ENV_PATH, "backend.env")
            if UPLOAD_DIR.exists():
                for path in UPLOAD_DIR.rglob("*"):
                    if path.is_file():
                        archive.write(path, str(Path("uploads") / path.relative_to(UPLOAD_DIR)))
    finally:
        temp_db.unlink(missing_ok=True)

    cutoff = datetime.now().timestamp() - KEEP_DAYS * 86400
    for old in BACKUP_DIR.glob("rpa-portal-*.zip"):
        if old.stat().st_mtime < cutoff:
            old.unlink(missing_ok=True)

    print(f"备份完成：{target}")


if __name__ == "__main__":
    main()
