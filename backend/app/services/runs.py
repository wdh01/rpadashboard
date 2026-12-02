from __future__ import annotations

import json
import threading
from datetime import timedelta
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import Flow, RunRecord, User
from ..prefect_client import PrefectError, prefect
from ..utils import duration_seconds, parse_iso, to_iso, truncate, utcnow
from .audit import write_audit
from .flow_params import load_parameters

ACTIVE_STATUSES = {"SUBMITTED", "PENDING", "SCHEDULED", "RUNNING", "CANCELLING"}
TERMINAL_STATUSES = {"COMPLETED", "FAILED", "CANCELLED", "CRASHED"}
CANCELLABLE_STATE_TYPES = {"PENDING", "SCHEDULED", "RUNNING", "CANCELLING"}

_STATUS_MAP = {
    "PENDING": "SCHEDULED",
    "SCHEDULED": "SCHEDULED",
    "RUNNING": "RUNNING",
    "CANCELLING": "CANCELLING",
    "COMPLETED": "COMPLETED",
    "FAILED": "FAILED",
    "CANCELLED": "CANCELLED",
    "CRASHED": "CRASHED",
    "PAUSED": "PAUSED",
}

_flow_locks: dict[str, threading.Lock] = {}
_flow_locks_guard = threading.Lock()


def _lock_for(flow_id: str) -> threading.Lock:
    with _flow_locks_guard:
        lock = _flow_locks.get(flow_id)
        if lock is None:
            lock = threading.Lock()
            _flow_locks[flow_id] = lock
        return lock


def status_from_state(state_type: str | None, fallback: str = "SUBMITTED") -> str:
    if not state_type:
        return fallback
    return _STATUS_MAP.get(state_type.upper(), state_type.upper())


def apply_prefect_data(record: RunRecord, data: dict[str, Any]) -> None:
    state = data.get("state") or {}
    state_type = (data.get("state_type") or state.get("type") or "").upper() or None
    state_name = data.get("state_name") or state.get("name")
    message = state.get("message")

    started = parse_iso(data.get("start_time"))
    ended = parse_iso(data.get("end_time"))
    state_time = parse_iso(state.get("timestamp"))

    if state_type:
        record.state_type = state_type
        record.status = status_from_state(state_type, record.status or "SUBMITTED")
    if state_name:
        record.state_name = state_name
    if message is not None:
        record.state_message = truncate(str(message))
    if started is not None:
        record.started_at = record.started_at or started
    if record.status in TERMINAL_STATUSES:
        record.ended_at = ended or record.ended_at or state_time or utcnow()
    elif ended is not None:
        record.ended_at = ended
    record.last_synced_at = utcnow()


def serialize_record(record: RunRecord) -> dict[str, Any]:
    status = record.status or "SUBMITTED"
    is_active = status in ACTIVE_STATUSES and status != "SUBMITTED"
    duration = None
    if record.started_at is not None:
        duration = duration_seconds(record.started_at, record.ended_at)
    return {
        "id": record.id,
        "flow_id": record.flow_id,
        "flow_name": record.flow.display_name if record.flow is not None else "",
        "deployment_id": record.deployment_id,
        "prefect_flow_run_id": record.prefect_flow_run_id,
        "prefect_run_name": record.prefect_run_name,
        "executor_id": record.executor_id,
        "executor_name": record.executor_name or "",
        "parameters": load_parameters(record.parameters_json),
        "user_id": record.user_id,
        "username": record.user.username if record.user is not None else "",
        "department_id": record.department_id,
        "department_name": record.department.name if record.department is not None else "",
        "status": status,
        "state_type": record.state_type,
        "state_name": record.state_name,
        "state_message": record.state_message,
        "is_external": record.is_external,
        "is_active": is_active,
        "created_at": to_iso(record.created_at),
        "submitted_at": to_iso(record.submitted_at),
        "started_at": to_iso(record.started_at),
        "ended_at": to_iso(record.ended_at),
        "duration_seconds": duration,
        "cancel_requested_at": to_iso(record.cancel_requested_at),
        "cancel_requested_by": record.cancel_requested_by,
        "last_synced_at": to_iso(record.last_synced_at),
        "prefect_url": prefect.flow_run_url(record.prefect_flow_run_id)
        if record.prefect_flow_run_id
        else None,
    }


def sync_record(db: Session, record: RunRecord, force: bool = False) -> RunRecord:
    if not record.prefect_flow_run_id:
        return record
    if record.status in TERMINAL_STATUSES and not force:
        return record
    if (
        not force
        and record.last_synced_at is not None
        and (utcnow() - record.last_synced_at).total_seconds() < 1.5
    ):
        return record
    try:
        data = prefect.get_flow_run(record.prefect_flow_run_id)
    except PrefectError:
        return record
    apply_prefect_data(record, data)
    db.commit()
    return record


def deployment_status(deployment_id: str, deployments: list[dict[str, Any]] | None = None) -> str:
    try:
        if deployments is None:
            deployments = prefect.list_deployments()
    except PrefectError:
        return "UNKNOWN"
    for item in deployments:
        if item.get("id") == deployment_id:
            if item.get("paused"):
                return "PAUSED"
            return item.get("status") or "READY"
    return "MISSING"


def _serialize_active(data: dict[str, Any], record: RunRecord | None) -> dict[str, Any]:
    state = data.get("state") or {}
    state_type = (data.get("state_type") or state.get("type") or "").upper() or None
    started = parse_iso(data.get("start_time"))
    parameters = load_parameters(record.parameters_json) if record is not None else {}
    if not parameters and isinstance(data.get("parameters"), dict):
        parameters = data.get("parameters") or {}
    return {
        "id": record.id if record is not None else None,
        "flow_id": record.flow_id if record is not None else None,
        "flow_name": record.flow.display_name if record is not None and record.flow is not None else "",
        "deployment_id": data.get("deployment_id"),
        "prefect_flow_run_id": data.get("id"),
        "prefect_run_name": data.get("name") or "",
        "executor_id": record.executor_id if record is not None else None,
        "executor_name": (record.executor_name if record is not None else "") or "",
        "parameters": parameters,
        "status": status_from_state(state_type, "SCHEDULED"),
        "state_type": state_type,
        "state_name": data.get("state_name") or state.get("name"),
        "state_message": truncate(state.get("message")),
        "is_external": record is None,
        "is_active": True,
        "created_at": to_iso(parse_iso(data.get("created"))),
        "submitted_at": to_iso(parse_iso(data.get("created"))),
        "started_at": to_iso(started),
        "ended_at": None,
        "duration_seconds": duration_seconds(started, None) if started else None,
        "cancel_requested_at": to_iso(record.cancel_requested_at) if record is not None else None,
        "cancel_requested_by": record.cancel_requested_by if record is not None else None,
        "last_synced_at": to_iso(record.last_synced_at) if record is not None else None,
        "prefect_url": prefect.flow_run_url(data.get("id") or ""),
    }


def get_current_run_state(db: Session, flow: Flow) -> dict[str, Any]:
    prefect_ok = True
    prefect_error = None
    active_data = None
    deployments: list[dict[str, Any]] = []

    try:
        deployments = prefect.list_deployments()
        actives = prefect.active_runs([flow.deployment_id], force=True)
        if actives:
            active_data = sorted(
                actives,
                key=lambda item: item.get("start_time")
                or item.get("expected_start_time")
                or item.get("created")
                or "",
                reverse=True,
            )[0]
    except PrefectError as exc:
        prefect_ok = False
        prefect_error = exc.message
        active_data = None

    latest = (
        db.query(RunRecord)
        .filter(RunRecord.flow_id == flow.id)
        .order_by(RunRecord.created_at.desc())
        .first()
    )

    active_record = None
    if active_data is not None:
        active_record = (
            db.query(RunRecord)
            .filter(RunRecord.prefect_flow_run_id == active_data.get("id"))
            .first()
        )
        if active_record is not None:
            apply_prefect_data(active_record, active_data)
            db.commit()
    elif latest is not None and latest.status in ACTIVE_STATUSES:
        sync_record(db, latest, force=True)
        latest = db.get(RunRecord, latest.id)

    if latest is not None and latest.status in ACTIVE_STATUSES and active_data is None:
        sync_record(db, latest, force=False)

    worker_online = prefect.is_worker_online(flow.work_pool_name) if prefect_ok else False
    status = deployment_status(flow.deployment_id, deployments) if prefect_ok else "UNKNOWN"

    can_run = (
        flow.is_enabled
        and status == "READY"
        and worker_online
        and (active_data is None or flow.allow_concurrent)
    )

    return {
        "active": _serialize_active(active_data, active_record) if active_data is not None else None,
        "latest": serialize_record(latest) if latest is not None else None,
        "prefect_ok": prefect_ok,
        "prefect_error": prefect_error,
        "worker_online": worker_online,
        "deployment_status": status,
        "can_run": can_run,
        "can_cancel": active_data is not None,
    }


def submit_run(
    db: Session,
    *,
    flow: Flow,
    user: User,
    executor_id: int,
    executor_name: str,
    client_token: str,
    parameters: dict[str, Any] | None = None,
    tags: list[str] | None = None,
) -> RunRecord:
    lock = _lock_for(flow.id)
    with lock:
        try:
            active = prefect.active_runs([flow.deployment_id], force=True)
        except PrefectError as exc:
            raise HTTPException(
                status_code=503,
                detail={"code": "prefect_error", "message": exc.message, "detail": exc.detail},
            ) from exc

        if active and not flow.allow_concurrent:
            current = active[0]
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "already_running",
                    "message": "该流程正在运行中，请等待结束或先停止",
                    "prefect_flow_run_id": current.get("id"),
                    "state_type": current.get("state_type"),
                },
            )

        run_name = f"{flow.deployment_name or flow.display_name}-{utcnow():%Y%m%d-%H%M%S}"
        run_parameters = parameters or {}
        run_tags = list(dict.fromkeys(["rpa-portal", *(tags or [])]))
        try:
            data = prefect.create_flow_run(
                deployment_id=flow.deployment_id,
                name=run_name,
                parameters=run_parameters,
                idempotency_key=f"portal:{flow.id}:{client_token}",
                tags=run_tags,
            )
        except PrefectError as exc:
            raise HTTPException(
                status_code=503,
                detail={"code": "prefect_error", "message": exc.message, "detail": exc.detail},
            ) from exc

        prefect_run_id = data.get("id")
        if not prefect_run_id:
            raise HTTPException(status_code=502, detail="任务服务未返回运行 ID")

        existing = (
            db.query(RunRecord).filter(RunRecord.prefect_flow_run_id == prefect_run_id).first()
        )
        if existing is not None:
            return existing

        record = RunRecord(
            flow_id=flow.id,
            deployment_id=flow.deployment_id,
            prefect_flow_run_id=prefect_run_id,
            user_id=user.id,
            department_id=user.department_id,
            executor_id=executor_id,
            executor_name=executor_name,
            parameters_json=json.dumps(run_parameters, ensure_ascii=False),
            prefect_run_name=data.get("name") or run_name,
            status="SUBMITTED",
            submitted_at=utcnow(),
        )
        apply_prefect_data(record, data)
        if record.status == "SUBMITTED":
            record.status = "SCHEDULED"
        db.add(record)
        write_audit(
            db,
            user=user,
            action="run.submit",
            target_type="flow",
            target_id=flow.id,
            detail={
                "flow": flow.display_name,
                "executor": executor_name,
                "prefect_flow_run_id": prefect_run_id,
                "parameter_names": sorted(run_parameters.keys()),
            },
        )
        try:
            db.commit()
        except Exception:
            db.rollback()
            try:
                prefect.cancel_flow_run(prefect_run_id, "门户保存运行记录失败，自动取消")
            except PrefectError:
                pass
            raise
        db.refresh(record)
        return record


def cancel_run(
    db: Session,
    *,
    flow: Flow,
    user: User,
    prefect_run_id: str,
    record: RunRecord | None = None,
) -> RunRecord:
    if record is None:
        record = (
            db.query(RunRecord)
            .filter(RunRecord.prefect_flow_run_id == prefect_run_id)
            .first()
        )

    try:
        data = prefect.get_flow_run(prefect_run_id)
    except PrefectError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "prefect_error", "message": exc.message, "detail": exc.detail},
        ) from exc

    if data.get("deployment_id") != flow.deployment_id:
        raise HTTPException(status_code=403, detail="该运行不属于当前流程")

    state_type = (data.get("state_type") or "").upper()
    if state_type not in CANCELLABLE_STATE_TYPES:
        raise HTTPException(
            status_code=409,
            detail={"code": "not_cancellable", "message": "当前运行已结束，无法停止"},
        )

    try:
        prefect.cancel_flow_run(prefect_run_id, f"用户在门户取消（{user.username}）")
    except PrefectError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "prefect_error", "message": exc.message, "detail": exc.detail},
        ) from exc

    if record is None:
        record = RunRecord(
            flow_id=flow.id,
            deployment_id=flow.deployment_id,
            prefect_flow_run_id=prefect_run_id,
            user_id=user.id,
            department_id=user.department_id,
            executor_id=None,
            executor_name="（外部发起）",
            prefect_run_name=data.get("name") or "",
            status="CANCELLING",
            is_external=True,
            submitted_at=parse_iso(data.get("created")) or utcnow(),
        )
        db.add(record)

    record.cancel_requested_at = utcnow()
    record.cancel_requested_by = user.id
    record.status = "CANCELLING"
    record.state_type = "CANCELLING"
    record.state_name = "Cancelling"
    apply_prefect_data(record, data)
    record.status = "CANCELLING"
    record.state_type = "CANCELLING"
    record.state_name = "Cancelling"
    record.ended_at = None

    write_audit(
        db,
        user=user,
        action="run.cancel",
        target_type="flow",
        target_id=flow.id,
        detail={
            "flow": flow.display_name,
            "prefect_flow_run_id": prefect_run_id,
            "executor": record.executor_name,
        },
    )
    db.commit()
    db.refresh(record)
    return record


def cleanup_old_runs(db: Session, retention_days: int) -> int:
    cutoff = utcnow() - timedelta(days=max(1, retention_days))
    count = (
        db.query(RunRecord)
        .filter(RunRecord.created_at < cutoff, RunRecord.status.in_(TERMINAL_STATUSES))
        .delete(synchronize_session=False)
    )
    db.commit()
    return int(count or 0)
