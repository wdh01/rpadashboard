from __future__ import annotations

import csv
import io
import logging
from datetime import datetime
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import client_ip, get_current_user
from ..models import Flow, FlowPermission, FlowTaskSource, User
from ..prefect_client import PrefectError, prefect
from ..schemas import TaskDataDeleteRequest, TaskDataUpdateRequest
from ..services.audit import write_audit
from ..services.task_data import (
    TaskDataError,
    build_meta,
    delete_task_row,
    export_rows,
    get_columns,
    get_detail,
    get_source,
    list_rows,
    update_task_row,
)
from ..taskdb import TaskDBError, serialize_value
from ..utils import to_iso
from .flows import get_visible_flow

router = APIRouter(prefix="/api/task-data", tags=["business"])
logger = logging.getLogger("rpa_portal.task_data")


def _data_error(exc: TaskDataError) -> HTTPException:
    return HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": exc.message},
    )


def _db_error(exc: TaskDBError) -> HTTPException:
    logger.warning("执行数据查询失败：%s", exc.detail or exc.message)
    return HTTPException(
        status_code=503,
        detail={
            "code": "task_db_error",
            "message": "执行数据服务暂时不可用，请稍后重试或联系管理员",
        },
    )


def _flow_or_404(db: Session, user: User, flow_id: str) -> Flow:
    # 管理员可以查看已停用流程的数据；部门账号仍按可见范围 + 启用状态校验
    return get_visible_flow(
        db,
        user,
        flow_id,
        require_enabled=user.role != "admin",
    )


def _enabled_source(db: Session, flow: Flow) -> FlowTaskSource:
    source = get_source(db, flow.id)
    if source is None or not source.is_enabled:
        raise HTTPException(
            status_code=404,
            detail={"code": "task_source_not_configured", "message": "该流程暂未配置执行数据"},
        )
    return source


def _ensure_flow_stopped(flow: Flow) -> None:
    try:
        active = prefect.active_runs([flow.deployment_id], force=True)
    except PrefectError as exc:
        # Prefect 不可用时不阻断业务修改，但页面仍会显示停止提醒
        logger.warning("无法确认流程 %s 运行状态：%s", flow.id, exc.message)
        return
    if active:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "flow_running",
                "message": "流程正在运行，请先停止自动化程序后再修改或删除",
            },
        )


@router.get("/flows")
def list_task_data_flows(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = (
        db.query(Flow, FlowTaskSource)
        .join(FlowTaskSource, FlowTaskSource.flow_id == Flow.id)
        .filter(
            Flow.is_deleted.is_(False),
            Flow.is_enabled.is_(True),
            FlowTaskSource.is_enabled.is_(True),
        )
    )
    if user.role != "admin":
        query = query.join(
            FlowPermission,
            FlowPermission.flow_id == Flow.id,
        ).filter(FlowPermission.user_id == user.id)
    rows = query.order_by(Flow.sort_order.asc(), Flow.display_name.asc()).all()
    return {
        "flows": [
            {
                "id": flow.id,
                "display_name": flow.display_name,
                "task_display_name": source.display_name or source.table_name,
                "updated_at": to_iso(source.updated_at),
            }
            for flow, source in rows
        ]
    }


@router.get("/{flow_id}/meta")
def task_data_meta(
    flow_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    flow = _flow_or_404(db, user, flow_id)
    source = get_source(db, flow.id)
    if source is None or not source.is_enabled:
        return {
            "configured": False,
            "flow_id": flow.id,
            "flow_name": flow.display_name,
        }
    try:
        meta = build_meta(source)
    except TaskDataError as exc:
        raise _data_error(exc) from exc
    meta["flow_name"] = flow.display_name
    return meta


@router.get("/{flow_id}/rows")
def task_data_rows(
    flow_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    flow = _flow_or_404(db, user, flow_id)
    source = _enabled_source(db, flow)
    try:
        columns = get_columns(source)
        data = list_rows(source, columns, request.query_params)
    except TaskDataError as exc:
        raise _data_error(exc) from exc
    except TaskDBError as exc:
        raise _db_error(exc) from exc
    data["queried_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return data


@router.get("/{flow_id}/rows/detail")
def task_data_detail(
    flow_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    key: str = Query(min_length=1, max_length=255),
):
    flow = _flow_or_404(db, user, flow_id)
    source = _enabled_source(db, flow)
    try:
        columns = get_columns(source)
        return get_detail(source, columns, key)
    except TaskDataError as exc:
        raise _data_error(exc) from exc
    except TaskDBError as exc:
        raise _db_error(exc) from exc


@router.post("/{flow_id}/rows/update")
def task_data_update(
    flow_id: str,
    payload: TaskDataUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    flow = _flow_or_404(db, user, flow_id)
    source = _enabled_source(db, flow)
    _ensure_flow_stopped(flow)
    try:
        columns = get_columns(source)
        before, item = update_task_row(source, columns, payload.key, payload.fields)
    except TaskDataError as exc:
        raise _data_error(exc) from exc
    except TaskDBError as exc:
        raise _db_error(exc) from exc

    write_audit(
        db,
        user=user,
        action="task_data.update",
        target_type="flow",
        target_id=flow.id,
        detail={
            "flow": flow.display_name,
            "database": source.database_name,
            "table": source.table_name,
            "key": payload.key,
            "fields": list(payload.fields.keys()),
            "before": before,
            "after": item,
            "reason": payload.reason,
        },
        ip=client_ip(request),
        commit=True,
    )
    return {"item": item}


@router.post("/{flow_id}/rows/delete")
def task_data_delete(
    flow_id: str,
    payload: TaskDataDeleteRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    flow = _flow_or_404(db, user, flow_id)
    source = _enabled_source(db, flow)
    _ensure_flow_stopped(flow)
    try:
        columns = get_columns(source)
        before = delete_task_row(source, columns, payload.key)
    except TaskDataError as exc:
        raise _data_error(exc) from exc
    except TaskDBError as exc:
        raise _db_error(exc) from exc

    write_audit(
        db,
        user=user,
        action="task_data.delete",
        target_type="flow",
        target_id=flow.id,
        detail={
            "flow": flow.display_name,
            "database": source.database_name,
            "table": source.table_name,
            "key": payload.key,
            "before": before,
            "reason": payload.reason,
        },
        ip=client_ip(request),
        commit=True,
    )
    return {"ok": True, "key": payload.key}


def _csv_safe(value: object) -> str:
    text = "" if value is None else str(value)
    if text and text[0] in {"=", "+", "-", "@"}:
        return "'" + text
    return text


def _display_value(column: dict, value: object) -> str:
    if value is None:
        return ""
    value_map = column.get("value_map") or {}
    if isinstance(value_map, dict):
        item = value_map.get(str(value))
        if isinstance(item, dict) and item.get("label"):
            return _csv_safe(item["label"])
    return _csv_safe(serialize_value(value))


@router.get("/{flow_id}/export")
def task_data_export(
    flow_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    flow = _flow_or_404(db, user, flow_id)
    source = _enabled_source(db, flow)
    try:
        columns = get_columns(source)
        list_columns, rows = export_rows(source, columns, request.query_params)
    except TaskDataError as exc:
        raise _data_error(exc) from exc
    except TaskDBError as exc:
        raise _db_error(exc) from exc

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([item.get("alias") or item.get("column") for item in list_columns])
    for row in rows:
        writer.writerow(
            [
                _display_value(item, row.get(item.get("column")))
                for item in list_columns
            ]
        )

    content = "\ufeff" + output.getvalue()
    filename = f"{flow.display_name}-执行数据-{datetime.now():%Y%m%d-%H%M%S}.csv"
    return StreamingResponse(
        iter([content]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
        },
    )
