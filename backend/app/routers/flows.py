from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import client_ip, get_current_user
from ..models import DocAttachment, DocImage, Executor, Flow, FlowPermission, RunRecord, User
from ..prefect_client import PrefectError, prefect
from ..schemas import CancelRequest, RunRequest
from ..services import settings as settings_service
from ..services.audit import write_audit
from ..services.flow_params import (
    ParamError,
    build_form,
    coerce_with_schema,
    load_defs,
    load_tags,
    missing_declared,
    resolve_parameters,
)
from ..services.runs import (
    _serialize_active,
    cancel_run,
    deployment_status,
    get_current_run_state,
    serialize_record,
    submit_run,
    sync_record,
)
from ..utils import to_iso

router = APIRouter(prefix="/api", tags=["business"])


def get_visible_flow(db: Session, user: User, flow_id: str, require_enabled: bool = True) -> Flow:
    flow = db.get(Flow, flow_id)
    if flow is None or flow.is_deleted:
        raise HTTPException(status_code=404, detail="流程不存在")
    if require_enabled and not flow.is_enabled:
        raise HTTPException(status_code=404, detail="流程未启用")
    if user.role != "admin":
        permission = (
            db.query(FlowPermission)
            .filter(FlowPermission.user_id == user.id, FlowPermission.flow_id == flow.id)
            .first()
        )
        if permission is None:
            raise HTTPException(status_code=404, detail="流程不存在")
    return flow


@router.get("/flows")
def list_flows(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    query = db.query(Flow).filter(Flow.is_deleted.is_(False), Flow.is_enabled.is_(True))
    if user.role != "admin":
        query = query.join(FlowPermission, FlowPermission.flow_id == Flow.id).filter(
            FlowPermission.user_id == user.id
        )
    flows = query.order_by(Flow.sort_order.asc(), Flow.display_name.asc()).all()

    prefect_ok = True
    prefect_error = None
    deployments: list[dict] = []
    active_map: dict[str, dict] = {}
    try:
        deployments = prefect.list_deployments()
        if flows:
            actives = prefect.active_runs([flow.deployment_id for flow in flows], force=True)
            for item in actives:
                key = item.get("deployment_id") or ""
                current = active_map.get(key)
                if current is None:
                    active_map[key] = item
                else:
                    current_start = current.get("start_time") or current.get("created") or ""
                    item_start = item.get("start_time") or item.get("created") or ""
                    if item_start > current_start:
                        active_map[key] = item
    except PrefectError as exc:
        prefect_ok = False
        prefect_error = exc.message

    prefect_runs = list(active_map.values())
    run_ids = [item.get("id") for item in prefect_runs if item.get("id")]
    records: dict[str, RunRecord] = {}
    if run_ids:
        for record in db.query(RunRecord).filter(RunRecord.prefect_flow_run_id.in_(run_ids)).all():
            records[record.prefect_flow_run_id or ""] = record

    pool_online: dict[str, bool] = {}
    for flow in flows:
        pool = flow.work_pool_name or settings.prefect_work_pool
        if pool not in pool_online:
            try:
                pool_online[pool] = prefect.is_worker_online(pool) if prefect_ok else False
            except PrefectError:
                pool_online[pool] = False

    result = []
    for flow in flows:
        status = deployment_status(flow.deployment_id, deployments) if prefect_ok else "UNKNOWN"
        worker_online = pool_online.get(flow.work_pool_name or settings.prefect_work_pool, False)
        active_data = active_map.get(flow.deployment_id)
        active_record = records.get(active_data.get("id") or "") if active_data else None
        active = _serialize_active(active_data, active_record) if active_data else None
        can_run = (
            flow.is_enabled
            and status == "READY"
            and worker_online
            and (active is None or flow.allow_concurrent)
        )
        result.append(
            {
                "id": flow.id,
                "display_name": flow.display_name,
                "description": flow.description,
                "deployment_id": flow.deployment_id,
                "deployment_name": flow.deployment_name,
                "prefect_flow_name": flow.prefect_flow_name,
                "work_pool_name": flow.work_pool_name,
                "sort_order": flow.sort_order,
                "allow_concurrent": flow.allow_concurrent,
                "deployment_status": status,
                "worker_online": worker_online,
                "active_run": active,
                "can_run": can_run,
                "can_cancel": active is not None,
                "doc_updated_at": to_iso(flow.updated_at),
            }
        )

    return {
        "flows": result,
        "prefect_ok": prefect_ok,
        "prefect_error": prefect_error,
    }


@router.get("/executors")
def list_executors(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    query = db.query(Executor).filter(Executor.is_active.is_(True))
    if user.role != "admin":
        if user.department_id is None:
            return {"executors": []}
        query = query.filter(Executor.department_id == user.department_id)
    executors = query.order_by(Executor.sort_order.asc(), Executor.name.asc()).all()
    return {
        "executors": [
            {
                "id": item.id,
                "name": item.name,
                "department_id": item.department_id,
                "has_business_user_id": bool((item.business_user_id or "").strip()),
            }
            for item in executors
        ]
    }


@router.get("/flows/{flow_id}")
def flow_detail(
    flow_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    flow = get_visible_flow(db, user, flow_id)
    return {
        "id": flow.id,
        "display_name": flow.display_name,
        "description": flow.description,
        "deployment_id": flow.deployment_id,
        "deployment_name": flow.deployment_name,
        "prefect_flow_name": flow.prefect_flow_name,
        "work_pool_name": flow.work_pool_name,
        "allow_concurrent": flow.allow_concurrent,
        "updated_at": to_iso(flow.updated_at),
    }


@router.get("/flows/{flow_id}/doc")
def flow_doc(
    flow_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    flow = get_visible_flow(db, user, flow_id)
    attachments = (
        db.query(DocAttachment)
        .filter(DocAttachment.flow_id == flow.id)
        .order_by(DocAttachment.created_at.desc())
        .all()
    )
    return {
        "flow_id": flow.id,
        "doc_html": flow.doc_html or "",
        "updated_at": to_iso(flow.updated_at),
        "attachments": [
            {
                "id": item.id,
                "original_name": item.original_name,
                "mime": item.mime,
                "size": item.size,
                "created_at": to_iso(item.created_at),
                "download_url": f"/api/flows/{flow.id}/attachments/{item.id}/download",
            }
            for item in attachments
        ],
    }


@router.get("/flows/{flow_id}/current")
def flow_current(
    flow_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    flow = get_visible_flow(db, user, flow_id)
    data = get_current_run_state(db, flow)
    data["flow"] = {
        "id": flow.id,
        "display_name": flow.display_name,
        "allow_concurrent": flow.allow_concurrent,
    }
    return data


def _get_executor_for_user(db: Session, user: User, executor_id: int) -> Executor:
    executor = db.get(Executor, executor_id)
    if executor is None or not executor.is_active:
        raise HTTPException(status_code=400, detail="执行者不存在或已停用")
    if user.role != "admin":
        if user.department_id is None or executor.department_id != user.department_id:
            raise HTTPException(status_code=403, detail="不能选择其他部门的执行者")
    return executor


@router.get("/flows/{flow_id}/run-form")
def flow_run_form(
    flow_id: str,
    executor_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    flow = get_visible_flow(db, user, flow_id)
    executor = _get_executor_for_user(db, user, executor_id)
    defs = load_defs(flow.param_config)
    return {
        "flow_id": flow.id,
        "executor": {"id": executor.id, "name": executor.name},
        "fields": build_form(defs, executor=executor, user=user),
        "configured": bool(defs),
    }


@router.post("/flows/{flow_id}/run")
def run_flow(
    flow_id: str,
    payload: RunRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    flow = get_visible_flow(db, user, flow_id)
    executor = _get_executor_for_user(db, user, payload.executor_id)

    deployments: list[dict] = []
    try:
        deployments = prefect.list_deployments()
        status = deployment_status(flow.deployment_id, deployments)
        if status != "READY":
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "deployment_not_ready",
                    "message": "流程暂时不可用，请稍后重试或联系管理员",
                },
            )
        if not prefect.is_worker_online(flow.work_pool_name):
            raise HTTPException(
                status_code=409,
                detail={"code": "worker_offline", "message": "任务服务暂时不可用，请稍后重试或联系管理员"},
            )
    except PrefectError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "prefect_error", "message": exc.message, "detail": exc.detail},
        ) from exc

    deployment = next(
        (item for item in deployments if item.get("id") == flow.deployment_id), None
    )
    schema = (deployment or {}).get("parameter_openapi_schema") or {}
    try:
        parameters = resolve_parameters(
            load_defs(flow.param_config),
            executor=executor,
            user=user,
            submitted=payload.parameters,
        )
        missing = missing_declared(parameters, schema)
        if missing:
            raise ParamError(
                "流程尚未声明以下参数："
                + "、".join(missing)
                + "，请联系管理员调整后再运行",
                code="param_not_declared",
            )
        parameters = coerce_with_schema(parameters, schema)
    except ParamError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": exc.code, "message": exc.message, "field": exc.field},
        ) from exc

    record = submit_run(
        db,
        flow=flow,
        user=user,
        executor_id=executor.id,
        executor_name=executor.name,
        client_token=payload.client_token,
        parameters=parameters,
        tags=load_tags(flow.run_tags),
    )
    return {"run": serialize_record(record)}


@router.post("/flows/{flow_id}/cancel")
def cancel_flow(
    flow_id: str,
    payload: CancelRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    flow = get_visible_flow(db, user, flow_id)
    prefect_run_id = payload.prefect_flow_run_id

    if not prefect_run_id:
        try:
            actives = prefect.active_runs([flow.deployment_id], force=True)
        except PrefectError as exc:
            raise HTTPException(
                status_code=503,
                detail={"code": "prefect_error", "message": exc.message, "detail": exc.detail},
            ) from exc
        if not actives:
            raise HTTPException(status_code=409, detail="当前没有正在运行的实例")
        prefect_run_id = actives[0].get("id")

    record = (
        db.query(RunRecord)
        .filter(RunRecord.prefect_flow_run_id == prefect_run_id)
        .first()
    )
    if record is None:
        runtime = settings_service.runtime_settings(db)
        if not runtime["allow_cancel_external"] and user.role != "admin":
            raise HTTPException(status_code=403, detail="该任务不是从本页面发起的，无法停止")
    record = cancel_run(
        db,
        flow=flow,
        user=user,
        prefect_run_id=prefect_run_id,
        record=record,
    )
    write_audit(
        db,
        user=user,
        action="run.cancel_requested",
        target_type="flow",
        target_id=flow.id,
        detail={"prefect_flow_run_id": prefect_run_id},
        ip=client_ip(request),
        commit=True,
    )
    return {"run": serialize_record(record)}


@router.get("/runs/{record_id}")
def get_run(
    record_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    record = db.get(RunRecord, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="运行记录不存在")
    if record.flow_id:
        get_visible_flow(db, user, record.flow_id, require_enabled=False)
    elif user.role != "admin":
        raise HTTPException(status_code=404, detail="运行记录不存在")
    sync_record(db, record)
    db.refresh(record)
    return {"run": serialize_record(record)}


@router.get("/flows/{flow_id}/attachments/{attachment_id}/download")
def download_attachment(
    flow_id: str,
    attachment_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    flow = get_visible_flow(db, user, flow_id, require_enabled=False)
    attachment = (
        db.query(DocAttachment)
        .filter(DocAttachment.id == attachment_id, DocAttachment.flow_id == flow.id)
        .first()
    )
    if attachment is None:
        raise HTTPException(status_code=404, detail="附件不存在")
    path = settings.upload_dir / "flows" / flow.id / "attachments" / attachment.stored_name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="附件文件不存在")
    headers = {
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(attachment.original_name)}"
    }
    return FileResponse(path, media_type=attachment.mime, headers=headers)


@router.get("/flows/{flow_id}/images/{stored_name}")
def get_doc_image(
    flow_id: str,
    stored_name: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    flow = get_visible_flow(db, user, flow_id, require_enabled=False)
    image = (
        db.query(DocImage)
        .filter(DocImage.flow_id == flow.id, DocImage.stored_name == stored_name)
        .first()
    )
    if image is None:
        raise HTTPException(status_code=404, detail="图片不存在")
    path = settings.upload_dir / "flows" / flow.id / "images" / image.stored_name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="图片文件不存在")
    return FileResponse(path, media_type=image.mime)
