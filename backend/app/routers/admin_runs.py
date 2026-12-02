from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import client_ip, require_admin
from ..models import Flow, RunRecord, User
from ..services.audit import write_audit
from ..services.flow_params import load_parameters
from ..services.runs import (
    ACTIVE_STATUSES,
    TERMINAL_STATUSES,
    cancel_run,
    serialize_record,
    sync_record,
)
from ..utils import duration_seconds, to_iso

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])
# 中国标准时间固定为 UTC+8，不涉及夏令时
LOCAL_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")


def _parse_date(value: str | None, end: bool = False) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="日期格式应为 YYYY-MM-DD") from exc
    if end:
        parsed += timedelta(days=1)
    return parsed


def _build_query(
    db: Session,
    *,
    flow_id: str | None,
    department_id: int | None,
    executor_id: int | None,
    status: str | None,
    start_date: str | None,
    end_date: str | None,
    q: str | None,
):
    query = db.query(RunRecord)
    if flow_id:
        query = query.filter(RunRecord.flow_id == flow_id)
    if department_id is not None:
        query = query.filter(RunRecord.department_id == department_id)
    if executor_id is not None:
        query = query.filter(RunRecord.executor_id == executor_id)
    if status:
        values = [item.strip().upper() for item in status.split(",") if item.strip()]
        if values:
            query = query.filter(RunRecord.status.in_(values))
    start = _parse_date(start_date)
    end = _parse_date(end_date, end=True)
    if start is not None:
        query = query.filter(RunRecord.created_at >= start)
    if end is not None:
        query = query.filter(RunRecord.created_at < end)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                RunRecord.prefect_run_name.like(like),
                RunRecord.executor_name.like(like),
                RunRecord.prefect_flow_run_id.like(like),
            )
        )
    return query


@router.get("/runs")
def list_runs(
    db: Session = Depends(get_db),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    flow_id: str | None = None,
    department_id: int | None = None,
    executor_id: int | None = None,
    status: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    q: str | None = None,
    sync: bool = True,
):
    query = _build_query(
        db,
        flow_id=flow_id,
        department_id=department_id,
        executor_id=executor_id,
        status=status,
        start_date=start_date,
        end_date=end_date,
        q=q,
    )
    total = query.count()
    items = (
        query.order_by(RunRecord.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    if sync:
        synced = 0
        for item in items:
            if item.status in ACTIVE_STATUSES and synced < 10:
                sync_record(db, item)
                synced += 1

    return {
        "items": [serialize_record(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/runs/export")
def export_runs(
    db: Session = Depends(get_db),
    flow_id: str | None = None,
    department_id: int | None = None,
    executor_id: int | None = None,
    status: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    q: str | None = None,
):
    query = _build_query(
        db,
        flow_id=flow_id,
        department_id=department_id,
        executor_id=executor_id,
        status=status,
        start_date=start_date,
        end_date=end_date,
        q=q,
    )
    items = query.order_by(RunRecord.created_at.desc()).limit(10000).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "提交时间",
            "流程",
            "部门",
            "账号",
            "执行者",
            "运行参数",
            "状态",
            "开始时间",
            "结束时间",
            "耗时(秒)",
            "Prefect 运行 ID",
            "运行名称",
            "失败/状态信息",
        ]
    )
    for item in items:
        writer.writerow(
            [
                _local_str(item.created_at),
                item.flow.display_name if item.flow is not None else "",
                item.department.name if item.department is not None else "",
                item.user.username if item.user is not None else "",
                item.executor_name,
                json.dumps(load_parameters(item.parameters_json), ensure_ascii=False),
                item.status,
                _local_str(item.started_at),
                _local_str(item.ended_at),
                duration_seconds(item.started_at, item.ended_at) or "",
                item.prefect_flow_run_id or "",
                item.prefect_run_name,
                item.state_message or "",
            ]
        )

    content = "\ufeff" + output.getvalue()
    filename = f"runs-{datetime.now(LOCAL_TZ):%Y%m%d-%H%M%S}.csv"
    return StreamingResponse(
        iter([content]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


def _local_str(value: datetime | None) -> str:
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(LOCAL_TZ).strftime("%Y-%m-%d %H:%M:%S")


@router.get("/runs/{record_id}")
def get_run_detail(record_id: str, db: Session = Depends(get_db)):
    item = db.get(RunRecord, record_id)
    if item is None:
        raise HTTPException(status_code=404, detail="运行记录不存在")
    sync_record(db, item)
    db.refresh(item)
    return {"run": serialize_record(item)}


@router.post("/runs/{record_id}/cancel")
def cancel_run_admin(
    record_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    record = db.get(RunRecord, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="运行记录不存在")
    if not record.prefect_flow_run_id:
        raise HTTPException(status_code=400, detail="该记录没有 Prefect 运行 ID")
    if record.status in TERMINAL_STATUSES:
        raise HTTPException(status_code=409, detail="运行已结束")
    flow = db.get(Flow, record.flow_id) if record.flow_id else None
    if flow is None:
        raise HTTPException(status_code=404, detail="流程不存在")

    result = cancel_run(
        db,
        flow=flow,
        user=user,
        prefect_run_id=record.prefect_flow_run_id,
        record=record,
    )
    write_audit(
        db,
        user=user,
        action="admin.run.cancel",
        target_type="run",
        target_id=record.id,
        detail={"prefect_flow_run_id": record.prefect_flow_run_id},
        ip=client_ip(request),
        commit=True,
    )
    return {"run": serialize_record(result)}
