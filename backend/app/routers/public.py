from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..prefect_client import prefect
from ..services import settings as settings_service
from ..utils import to_iso, utcnow

router = APIRouter(prefix="/api", tags=["public"])


@router.get("/public/config")
def public_config(db: Session = Depends(get_db)):
    runtime = settings_service.runtime_settings(db)
    return {
        "portal_name": runtime["portal_name"],
        "announcement": runtime["announcement"],
        "version": settings.app_version,
    }


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db_ok = True
    db_error = None
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        db_ok = False
        db_error = str(exc)

    prefect_health = prefect.health()
    worker_online = False
    if prefect_health.get("ok"):
        try:
            worker_online = prefect.is_worker_online(settings.prefect_work_pool)
        except Exception:  # noqa: BLE001
            worker_online = False

    return {
        "ok": bool(db_ok and prefect_health.get("ok")),
        "time": to_iso(utcnow()),
        "version": settings.app_version,
        "database": {"ok": db_ok, "error": db_error},
        "prefect": prefect_health,
        "worker": {
            "work_pool": settings.prefect_work_pool,
            "online": worker_online,
        },
    }
