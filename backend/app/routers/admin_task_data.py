from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from .. import taskdb
from ..config import settings
from ..database import get_db
from ..deps import client_ip, require_admin
from ..models import Flow, FlowTaskSource, User
from ..schemas import TaskSourcePreview, TaskSourceSave
from ..services.audit import write_audit
from ..services.task_data import (
    TaskDataError,
    preview,
    source_payload,
    validate_config,
)
from ..taskdb import TaskDBError
from ..utils import to_iso

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])
logger = logging.getLogger("rpa_portal.task_data")


def _task_data_error(exc: TaskDataError) -> HTTPException:
    return HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": exc.message},
    )


def _db_error(exc: TaskDBError) -> HTTPException:
    message = exc.detail or exc.message
    logger.warning("执行数据库访问失败：%s", message)
    return HTTPException(
        status_code=503,
        detail={"code": "task_db_error", "message": f"执行数据库不可用：{message}"},
    )


def _get_flow(db: Session, flow_id: str) -> Flow:
    flow = db.get(Flow, flow_id)
    if flow is None or flow.is_deleted:
        raise HTTPException(status_code=404, detail="流程不存在")
    return flow


def _column_count(source: FlowTaskSource) -> int:
    try:
        value = json.loads(source.columns_json or "[]")
        return len(value) if isinstance(value, list) else 0
    except Exception:  # noqa: BLE001
        return 0


@router.get("/task-db/status")
def task_db_status():
    if not settings.task_db_configured:
        return {
            "ok": False,
            "configured": False,
            "error": "未配置执行数据库，请在 backend/.env 填写 TASK_DB_* 配置",
        }
    try:
        data = taskdb.test_connection()
        return {"ok": True, "configured": True, **data}
    except TaskDBError as exc:
        return {
            "ok": False,
            "configured": True,
            "error": exc.detail or exc.message,
            "host": settings.task_db_host,
            "port": settings.task_db_port,
            "user": settings.task_db_user,
        }


@router.get("/task-db/databases")
def task_db_databases():
    try:
        return {"databases": taskdb.list_databases()}
    except TaskDBError as exc:
        raise _db_error(exc) from exc


@router.get("/task-db/tables")
def task_db_tables(database: str = Query(min_length=1, max_length=128)):
    try:
        return {"database": database, "tables": taskdb.list_tables(database)}
    except TaskDBError as exc:
        raise _db_error(exc) from exc


@router.get("/task-db/columns")
def task_db_columns(
    database: str = Query(min_length=1, max_length=128),
    table: str = Query(min_length=1, max_length=128),
):
    try:
        return {
            "database": database,
            "table": table,
            "columns": taskdb.list_columns(database, table),
        }
    except TaskDBError as exc:
        raise _db_error(exc) from exc


@router.get("/task-db/values")
def task_db_values(
    database: str = Query(min_length=1, max_length=128),
    table: str = Query(min_length=1, max_length=128),
    column: str = Query(min_length=1, max_length=128),
    limit: int = Query(default=50, ge=1, le=200),
):
    try:
        return {
            "values": taskdb.distinct_values(database, table, column, limit=limit),
        }
    except TaskDBError as exc:
        raise _db_error(exc) from exc


@router.get("/task-sources")
def list_task_sources(db: Session = Depends(get_db)):
    flows = (
        db.query(Flow)
        .filter(Flow.is_deleted.is_(False))
        .order_by(Flow.sort_order.asc(), Flow.display_name.asc())
        .all()
    )
    sources = {
        item.flow_id: item
        for item in db.query(FlowTaskSource).all()
    }
    result = []
    for flow in flows:
        source = sources.get(flow.id)
        result.append(
            {
                "flow_id": flow.id,
                "flow_name": flow.display_name,
                "deployment_name": flow.deployment_name,
                "is_enabled": flow.is_enabled,
                "source": (
                    {
                        "display_name": source.display_name or source.table_name,
                        "database_name": source.database_name,
                        "table_name": source.table_name,
                        "key_column": source.key_column,
                        "column_count": _column_count(source),
                        "is_enabled": source.is_enabled,
                        "updated_at": to_iso(source.updated_at),
                    }
                    if source is not None
                    else None
                ),
            }
        )
    return {"flows": result}


@router.get("/flows/{flow_id}/task-source")
def get_task_source(flow_id: str, db: Session = Depends(get_db)):
    flow = _get_flow(db, flow_id)
    source = (
        db.query(FlowTaskSource)
        .filter(FlowTaskSource.flow_id == flow.id)
        .first()
    )
    return {
        "flow": {
            "id": flow.id,
            "display_name": flow.display_name,
            "deployment_name": flow.deployment_name,
        },
        "source": source_payload(source),
    }


@router.put("/flows/{flow_id}/task-source")
def save_task_source(
    flow_id: str,
    payload: TaskSourceSave,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    flow = _get_flow(db, flow_id)
    try:
        normalized, _ = validate_config(payload.model_dump())
    except TaskDataError as exc:
        raise _task_data_error(exc) from exc
    except TaskDBError as exc:
        raise _db_error(exc) from exc

    source = (
        db.query(FlowTaskSource)
        .filter(FlowTaskSource.flow_id == flow.id)
        .first()
    )
    before = source_payload(source) if source is not None else None
    if source is None:
        source = FlowTaskSource(flow_id=flow.id, created_by=user.id)
        db.add(source)

    source.display_name = normalized["display_name"]
    source.database_name = normalized["database_name"]
    source.table_name = normalized["table_name"]
    source.key_column = normalized["key_column"]
    source.default_order_column = normalized["default_order_column"]
    source.default_order_direction = normalized["default_order_direction"]
    source.columns_json = json.dumps(normalized["columns"], ensure_ascii=False)
    source.page_size = normalized["page_size"]
    source.is_enabled = normalized["is_enabled"]

    write_audit(
        db,
        user=user,
        action="admin.task_source.save",
        target_type="flow",
        target_id=flow.id,
        detail={
            "flow": flow.display_name,
            "before": before,
            "after": {
                "display_name": source.display_name,
                "database_name": source.database_name,
                "table_name": source.table_name,
                "key_column": source.key_column,
                "column_count": len(normalized["columns"]),
                "is_enabled": source.is_enabled,
            },
        },
        ip=client_ip(request),
    )
    db.commit()
    db.refresh(source)
    return {"source": source_payload(source)}


@router.delete("/flows/{flow_id}/task-source")
def delete_task_source(
    flow_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    flow = _get_flow(db, flow_id)
    source = (
        db.query(FlowTaskSource)
        .filter(FlowTaskSource.flow_id == flow.id)
        .first()
    )
    if source is None:
        return {"ok": True}
    db.delete(source)
    write_audit(
        db,
        user=user,
        action="admin.task_source.delete",
        target_type="flow",
        target_id=flow.id,
        detail={"flow": flow.display_name, "table": source.table_name},
        ip=client_ip(request),
    )
    db.commit()
    return {"ok": True}


@router.post("/flows/{flow_id}/task-source/preview")
def preview_task_source(
    flow_id: str,
    payload: TaskSourcePreview,
    db: Session = Depends(get_db),
):
    _get_flow(db, flow_id)
    try:
        normalized, meta = validate_config(payload.model_dump())
        result = preview(normalized, meta, limit=payload.limit)
    except TaskDataError as exc:
        raise _task_data_error(exc) from exc
    except TaskDBError as exc:
        raise _db_error(exc) from exc
    return result
