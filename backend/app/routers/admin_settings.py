from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import client_ip, require_admin
from ..models import AuditLog, RunRecord, User
from ..prefect_client import prefect
from ..schemas import SettingsUpdate
from ..services import settings as settings_service
from ..services.audit import write_audit
from ..services.runs import cleanup_old_runs
from ..utils import to_iso

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/settings")
def get_settings(db: Session = Depends(get_db)):
    runtime = settings_service.runtime_settings(db)
    health = prefect.health()
    deployment_count = 0
    worker_online = False
    if health.get("ok"):
        try:
            deployment_count = len(prefect.list_deployments(force=True))
            worker_online = prefect.is_worker_online(settings.prefect_work_pool)
        except Exception:  # noqa: BLE001
            pass
    return {
        "settings": runtime,
        "system": {
            "app_version": settings.app_version,
            "prefect_url": settings.prefect_api_url,
            "prefect_ui_url": settings.prefect_ui_url,
            "work_pool": settings.prefect_work_pool,
            "prefect_ok": health.get("ok"),
            "prefect_version": health.get("version"),
            "prefect_error": health.get("error"),
            "deployment_count": deployment_count,
            "worker_online": worker_online,
            "database_url": settings.resolved_database_url,
            "upload_dir": str(settings.upload_dir),
            "run_retention_days_env": settings.run_retention_days,
        },
    }


@router.put("/settings")
def update_settings(
    payload: SettingsUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    settings_service.set_value(db, "portal_name", payload.portal_name.strip())
    settings_service.set_value(db, "announcement", payload.announcement)
    settings_service.set_value(db, "run_retention_days", str(payload.run_retention_days))
    settings_service.set_value(
        db, "allow_cancel_external", "true" if payload.allow_cancel_external else "false"
    )
    write_audit(
        db,
        user=user,
        action="admin.settings.update",
        target_type="settings",
        detail=payload.model_dump(),
        ip=client_ip(request),
    )
    db.commit()
    return {"settings": settings_service.runtime_settings(db)}


@router.post("/maintenance/cleanup")
def cleanup_runs(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    runtime = settings_service.runtime_settings(db)
    count = cleanup_old_runs(db, runtime["run_retention_days"])
    write_audit(
        db,
        user=user,
        action="admin.maintenance.cleanup",
        target_type="run",
        detail={"deleted": count, "retention_days": runtime["run_retention_days"]},
        ip=client_ip(request),
        commit=True,
    )
    return {"deleted": count}


@router.get("/audit")
def list_audit(
    db: Session = Depends(get_db),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    action: str | None = None,
    username: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    q: str | None = None,
):
    query = db.query(AuditLog)
    if action:
        query = query.filter(AuditLog.action.like(f"%{action.strip()}%"))
    if username:
        query = query.filter(AuditLog.username.like(f"%{username.strip()}%"))
    if start_date:
        try:
            query = query.filter(
                AuditLog.created_at >= datetime.strptime(start_date, "%Y-%m-%d")
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="日期格式应为 YYYY-MM-DD") from exc
    if end_date:
        try:
            query = query.filter(
                AuditLog.created_at
                < datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="日期格式应为 YYYY-MM-DD") from exc
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                AuditLog.detail.like(like),
                AuditLog.target_id.like(like),
                AuditLog.username.like(like),
            )
        )

    total = query.count()
    items = (
        query.order_by(AuditLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "items": [
            {
                "id": item.id,
                "user_id": item.user_id,
                "username": item.username,
                "action": item.action,
                "target_type": item.target_type,
                "target_id": item.target_id,
                "detail": item.detail,
                "ip": item.ip,
                "created_at": to_iso(item.created_at),
            }
            for item in items
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
