from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import client_ip, require_admin
from ..models import DocAttachment, DocImage, DocVersion, Flow, FlowPermission, User
from ..prefect_client import PrefectError, prefect
from ..schemas import DocUpdate, FlowCreate, FlowParamsSave, FlowUpdate, VisibilityUpdate
from ..security import (
    ALLOWED_ATTACHMENT_EXTENSIONS,
    attachment_mime,
    inspect_image,
    safe_filename,
    sanitize_html,
)
from ..services.audit import write_audit
from ..services.flow_params import (
    ParamError,
    dump_defs,
    dump_tags,
    load_defs,
    load_tags,
    normalize_defs,
    normalize_tags,
    suggest_from_schema,
)
from ..services.runs import deployment_status
from ..utils import to_iso, utcnow

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def _flow_payload(flow: Flow, *, includes_doc: bool = False) -> dict:
    data = {
        "id": flow.id,
        "display_name": flow.display_name,
        "description": flow.description,
        "deployment_id": flow.deployment_id,
        "deployment_name": flow.deployment_name,
        "prefect_flow_name": flow.prefect_flow_name,
        "work_pool_name": flow.work_pool_name,
        "sort_order": flow.sort_order,
        "is_enabled": flow.is_enabled,
        "allow_concurrent": flow.allow_concurrent,
        "param_count": len(load_defs(flow.param_config)),
        "run_tags": load_tags(flow.run_tags),
        "permission_count": len(flow.permissions),
        "attachment_count": len(flow.attachments),
        "created_at": to_iso(flow.created_at),
        "updated_at": to_iso(flow.updated_at),
    }
    if includes_doc:
        data["doc_html"] = flow.doc_html or ""
    return data


def _next_version(db: Session, flow_id: str) -> int:
    value = (
        db.query(func.max(DocVersion.version))
        .filter(DocVersion.flow_id == flow_id)
        .scalar()
    )
    return int(value or 0) + 1


def _prune_versions(db: Session, flow_id: str, keep: int = 50) -> None:
    ids = [
        row[0]
        for row in db.query(DocVersion.id)
        .filter(DocVersion.flow_id == flow_id)
        .order_by(DocVersion.version.desc())
        .offset(keep)
        .all()
    ]
    if ids:
        db.query(DocVersion).filter(DocVersion.id.in_(ids)).delete(synchronize_session=False)


def _active_runs(flow: Flow) -> list[dict]:
    try:
        return prefect.active_runs([flow.deployment_id], force=True)
    except PrefectError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "prefect_error", "message": exc.message, "detail": exc.detail},
        ) from exc


def _flow_dir(flow_id: str, kind: str) -> Path:
    path = settings.upload_dir / "flows" / flow_id / kind
    path.mkdir(parents=True, exist_ok=True)
    return path


def _attachment_payload(item: DocAttachment) -> dict:
    return {
        "id": item.id,
        "original_name": item.original_name,
        "mime": item.mime,
        "size": item.size,
        "created_at": to_iso(item.created_at),
        "download_url": f"/api/flows/{item.flow_id}/attachments/{item.id}/download",
    }


# ---------------------------------------------------------------- deployments
@router.get("/deployments")
def list_prefect_deployments(db: Session = Depends(get_db)):
    try:
        deployments = prefect.list_deployments(force=True)
    except PrefectError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "prefect_error", "message": exc.message, "detail": exc.detail},
        ) from exc

    added = {
        item.deployment_id: item
        for item in db.query(Flow).filter(Flow.is_deleted.is_(False)).all()
    }
    result = []
    for item in deployments:
        flow = added.get(item["id"])
        result.append(
            {
                **item,
                "added": flow is not None,
                "added_flow_id": flow.id if flow is not None else None,
                "added_display_name": flow.display_name if flow is not None else None,
            }
        )
    return {"deployments": result}


# ---------------------------------------------------------------------- flows
@router.get("/flows")
def list_flows(db: Session = Depends(get_db)):
    flows = (
        db.query(Flow)
        .filter(Flow.is_deleted.is_(False))
        .order_by(Flow.sort_order.asc(), Flow.display_name.asc())
        .all()
    )
    deployments: list[dict] = []
    try:
        deployments = prefect.list_deployments()
    except PrefectError:
        deployments = []
    return {
        "flows": [
            {
                **_flow_payload(flow),
                "deployment_status": deployment_status(flow.deployment_id, deployments),
            }
            for flow in flows
        ]
    }


@router.post("/flows")
def create_flow(
    payload: FlowCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    try:
        deployment = prefect.get_deployment(payload.deployment_id)
    except PrefectError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "prefect_error", "message": exc.message, "detail": exc.detail},
        ) from exc
    if deployment is None:
        raise HTTPException(status_code=404, detail="Prefect 部署不存在")

    existing = db.query(Flow).filter(Flow.deployment_id == payload.deployment_id).first()
    if existing is not None and not existing.is_deleted:
        raise HTTPException(status_code=409, detail="该 Prefect 部署已添加")

    if existing is not None:
        flow = existing
        flow.is_deleted = False
    else:
        flow = Flow(deployment_id=payload.deployment_id)
        db.add(flow)

    flow.display_name = payload.display_name.strip()
    flow.description = payload.description
    flow.deployment_name = deployment.get("name") or ""
    flow.prefect_flow_name = deployment.get("flow_name") or ""
    flow.work_pool_name = deployment.get("work_pool_name") or ""
    flow.sort_order = payload.sort_order
    flow.is_enabled = payload.is_enabled
    flow.allow_concurrent = payload.allow_concurrent
    if existing is None:
        flow.doc_html = ""

    write_audit(
        db,
        user=user,
        action="admin.flow.create",
        target_type="flow",
        target_id=flow.id,
        detail={
            "display_name": flow.display_name,
            "deployment_id": flow.deployment_id,
            "deployment_name": flow.deployment_name,
        },
        ip=client_ip(request),
    )
    db.commit()
    db.refresh(flow)
    return {"flow": _flow_payload(flow, includes_doc=True)}


@router.get("/flows/{flow_id}")
def get_flow(flow_id: str, db: Session = Depends(get_db)):
    flow = db.get(Flow, flow_id)
    if flow is None or flow.is_deleted:
        raise HTTPException(status_code=404, detail="流程不存在")

    deployments: list[dict] = []
    try:
        deployments = prefect.list_deployments()
    except PrefectError:
        deployments = []

    versions = (
        db.query(DocVersion)
        .filter(DocVersion.flow_id == flow.id)
        .order_by(DocVersion.version.desc())
        .limit(50)
        .all()
    )
    user_ids = [item.created_by for item in versions if item.created_by]
    users = {
        item.id: item
        for item in db.query(User).filter(User.id.in_(user_ids)).all()
    } if user_ids else {}

    attachments = (
        db.query(DocAttachment)
        .filter(DocAttachment.flow_id == flow.id)
        .order_by(DocAttachment.created_at.desc())
        .all()
    )
    permission_users = [permission.user for permission in flow.permissions if permission.user]
    return {
        "flow": _flow_payload(flow, includes_doc=True),
        "deployment_status": deployment_status(flow.deployment_id, deployments),
        "permissions": [
            {
                "user_id": item.id,
                "username": item.username,
                "display_name": item.display_name,
                "department_id": item.department_id,
                "department_name": item.department.name if item.department is not None else "",
            }
            for item in permission_users
        ],
        "versions": [
            {
                "id": item.id,
                "version": item.version,
                "size": len(item.doc_html or ""),
                "created_by": users[item.created_by].username if item.created_by in users else "",
                "created_at": to_iso(item.created_at),
                "doc_html": item.doc_html,
            }
            for item in versions
        ],
        "attachments": [_attachment_payload(item) for item in attachments],
    }


@router.patch("/flows/{flow_id}")
def update_flow(
    flow_id: str,
    payload: FlowUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    flow = db.get(Flow, flow_id)
    if flow is None or flow.is_deleted:
        raise HTTPException(status_code=404, detail="流程不存在")

    if payload.is_enabled is False and flow.is_enabled:
        if _active_runs(flow):
            raise HTTPException(status_code=409, detail="流程正在运行，不能停用")

    if payload.display_name is not None:
        flow.display_name = payload.display_name.strip()
    if payload.description is not None:
        flow.description = payload.description
    if payload.sort_order is not None:
        flow.sort_order = payload.sort_order
    if payload.is_enabled is not None:
        flow.is_enabled = payload.is_enabled
    if payload.allow_concurrent is not None:
        flow.allow_concurrent = payload.allow_concurrent

    write_audit(
        db,
        user=user,
        action="admin.flow.update",
        target_type="flow",
        target_id=flow.id,
        detail=payload.model_dump(exclude_none=True),
        ip=client_ip(request),
    )
    db.commit()
    db.refresh(flow)
    return {"flow": _flow_payload(flow, includes_doc=True)}


@router.get("/flows/{flow_id}/parameters")
def get_flow_parameters(flow_id: str, db: Session = Depends(get_db)):
    flow = db.get(Flow, flow_id)
    if flow is None or flow.is_deleted:
        raise HTTPException(status_code=404, detail="流程不存在")

    schema: dict = {}
    try:
        deployment = prefect.get_deployment(flow.deployment_id)
        if deployment is not None:
            schema = deployment.get("parameter_openapi_schema") or {}
    except PrefectError:
        schema = {}

    properties = schema.get("properties") if isinstance(schema, dict) else {}
    return {
        "defs": load_defs(flow.param_config),
        "tags": load_tags(flow.run_tags),
        "deployment_schema": schema,
        "schema_parameters": sorted(properties.keys()) if isinstance(properties, dict) else [],
        "suggested": suggest_from_schema(schema),
    }


@router.put("/flows/{flow_id}/parameters")
def save_flow_parameters(
    flow_id: str,
    payload: FlowParamsSave,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    flow = db.get(Flow, flow_id)
    if flow is None or flow.is_deleted:
        raise HTTPException(status_code=404, detail="流程不存在")

    try:
        defs = normalize_defs([item.model_dump() for item in payload.defs])
        tags = normalize_tags(payload.tags)
    except ParamError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": exc.code, "message": exc.message, "field": exc.field},
        ) from exc

    flow.param_config = dump_defs(defs)
    flow.run_tags = dump_tags(tags)
    flow.updated_at = utcnow()
    write_audit(
        db,
        user=user,
        action="admin.flow.save_parameters",
        target_type="flow",
        target_id=flow.id,
        detail={
            "display_name": flow.display_name,
            "parameter_names": [item["name"] for item in defs],
            "tags": tags,
        },
        ip=client_ip(request),
    )
    db.commit()
    db.refresh(flow)
    return {"defs": defs, "tags": tags, "updated_at": to_iso(flow.updated_at)}


@router.delete("/flows/{flow_id}")
def delete_flow(
    flow_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    flow = db.get(Flow, flow_id)
    if flow is None or flow.is_deleted:
        raise HTTPException(status_code=404, detail="流程不存在")
    if _active_runs(flow):
        raise HTTPException(status_code=409, detail="流程正在运行，不能删除")

    flow.is_deleted = True
    flow.is_enabled = False
    write_audit(
        db,
        user=user,
        action="admin.flow.delete",
        target_type="flow",
        target_id=flow.id,
        detail={"display_name": flow.display_name, "deployment_id": flow.deployment_id},
        ip=client_ip(request),
    )
    db.commit()
    return {"ok": True}


@router.put("/flows/{flow_id}/permissions")
def set_flow_permissions(
    flow_id: str,
    payload: VisibilityUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    flow = db.get(Flow, flow_id)
    if flow is None or flow.is_deleted:
        raise HTTPException(status_code=404, detail="流程不存在")

    valid_ids = {
        row[0]
        for row in db.query(User.id)
        .filter(User.id.in_(payload.user_ids), User.role == "dept")
        .all()
    } if payload.user_ids else set()

    db.query(FlowPermission).filter(FlowPermission.flow_id == flow.id).delete(
        synchronize_session=False
    )
    for user_id in valid_ids:
        db.add(FlowPermission(user_id=user_id, flow_id=flow.id))

    write_audit(
        db,
        user=user,
        action="admin.flow.set_permissions",
        target_type="flow",
        target_id=flow.id,
        detail={"display_name": flow.display_name, "user_ids": sorted(valid_ids)},
        ip=client_ip(request),
    )
    db.commit()
    return {"ok": True, "user_ids": sorted(valid_ids)}


# ------------------------------------------------------------------------ doc
@router.put("/flows/{flow_id}/doc")
def save_doc(
    flow_id: str,
    payload: DocUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    flow = db.get(Flow, flow_id)
    if flow is None or flow.is_deleted:
        raise HTTPException(status_code=404, detail="流程不存在")

    cleaned = sanitize_html(payload.doc_html)
    if cleaned == (flow.doc_html or ""):
        return {"ok": True, "changed": False, "version": None}

    version = _next_version(db, flow.id)
    db.add(
        DocVersion(
            flow_id=flow.id,
            version=version,
            doc_html=cleaned,
            created_by=user.id,
        )
    )
    flow.doc_html = cleaned
    flow.updated_at = utcnow()
    _prune_versions(db, flow.id)

    write_audit(
        db,
        user=user,
        action="admin.flow.save_doc",
        target_type="flow",
        target_id=flow.id,
        detail={"display_name": flow.display_name, "version": version, "size": len(cleaned)},
        ip=client_ip(request),
    )
    db.commit()
    return {"ok": True, "changed": True, "version": version, "updated_at": to_iso(flow.updated_at)}


@router.post("/flows/{flow_id}/versions/{version_id}/restore")
def restore_doc(
    flow_id: str,
    version_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    flow = db.get(Flow, flow_id)
    if flow is None or flow.is_deleted:
        raise HTTPException(status_code=404, detail="流程不存在")
    version = (
        db.query(DocVersion)
        .filter(DocVersion.id == version_id, DocVersion.flow_id == flow.id)
        .first()
    )
    if version is None:
        raise HTTPException(status_code=404, detail="版本不存在")

    new_version = _next_version(db, flow.id)
    db.add(
        DocVersion(
            flow_id=flow.id,
            version=new_version,
            doc_html=version.doc_html,
            created_by=user.id,
        )
    )
    flow.doc_html = version.doc_html
    flow.updated_at = utcnow()
    _prune_versions(db, flow.id)
    write_audit(
        db,
        user=user,
        action="admin.flow.restore_doc",
        target_type="flow",
        target_id=flow.id,
        detail={"restored_version": version.version, "new_version": new_version},
        ip=client_ip(request),
    )
    db.commit()
    return {"ok": True, "version": new_version, "doc_html": flow.doc_html}


# ---------------------------------------------------------------------- files
@router.post("/flows/{flow_id}/images")
async def upload_doc_image(
    flow_id: str,
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    flow = db.get(Flow, flow_id)
    if flow is None or flow.is_deleted:
        raise HTTPException(status_code=404, detail="流程不存在")

    data = await file.read()
    if len(data) > settings.max_image_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"图片不能超过 {settings.max_image_mb}MB")
    info = inspect_image(data)
    if info is None:
        raise HTTPException(status_code=400, detail="仅支持 PNG/JPG/GIF/WEBP 图片")
    extension, mime = info

    stored_name = f"{uuid.uuid4().hex}.{extension}"
    path = _flow_dir(flow.id, "images") / stored_name
    path.write_bytes(data)

    item = DocImage(
        flow_id=flow.id,
        stored_name=stored_name,
        original_name=safe_filename(file.filename),
        mime=mime,
        size=len(data),
        uploaded_by=user.id,
    )
    db.add(item)
    write_audit(
        db,
        user=user,
        action="admin.flow.upload_image",
        target_type="flow",
        target_id=flow.id,
        detail={"name": item.original_name, "size": len(data)},
        ip=client_ip(request),
    )
    db.commit()
    return {
        "url": f"/api/flows/{flow.id}/images/{stored_name}",
        "stored_name": stored_name,
        "original_name": item.original_name,
    }


@router.delete("/flows/{flow_id}/images/{image_id}")
def delete_doc_image(
    flow_id: str,
    image_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    flow = db.get(Flow, flow_id)
    if flow is None or flow.is_deleted:
        raise HTTPException(status_code=404, detail="流程不存在")
    image = (
        db.query(DocImage)
        .filter(DocImage.id == image_id, DocImage.flow_id == flow.id)
        .first()
    )
    if image is None:
        raise HTTPException(status_code=404, detail="图片不存在")
    path = settings.upload_dir / "flows" / flow.id / "images" / image.stored_name
    if path.is_file():
        path.unlink(missing_ok=True)
    db.delete(image)
    write_audit(
        db,
        user=user,
        action="admin.flow.delete_image",
        target_type="flow",
        target_id=flow.id,
        detail={"name": image.original_name},
        ip=client_ip(request),
    )
    db.commit()
    return {"ok": True}


@router.post("/flows/{flow_id}/attachments")
async def upload_attachment(
    flow_id: str,
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    flow = db.get(Flow, flow_id)
    if flow is None or flow.is_deleted:
        raise HTTPException(status_code=404, detail="流程不存在")

    original_name = safe_filename(file.filename)
    suffix, mime = attachment_mime(original_name)
    if suffix not in ALLOWED_ATTACHMENT_EXTENSIONS:
        raise HTTPException(status_code=400, detail="不支持的附件类型")

    data = await file.read()
    if len(data) > settings.max_attachment_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"附件不能超过 {settings.max_attachment_mb}MB")

    stored_name = f"{uuid.uuid4().hex}{suffix}"
    path = _flow_dir(flow.id, "attachments") / stored_name
    path.write_bytes(data)

    item = DocAttachment(
        flow_id=flow.id,
        stored_name=stored_name,
        original_name=original_name,
        mime=mime,
        size=len(data),
        uploaded_by=user.id,
    )
    db.add(item)
    write_audit(
        db,
        user=user,
        action="admin.flow.upload_attachment",
        target_type="flow",
        target_id=flow.id,
        detail={"name": original_name, "size": len(data)},
        ip=client_ip(request),
    )
    db.commit()
    db.refresh(item)
    return {"attachment": _attachment_payload(item)}


@router.delete("/flows/{flow_id}/attachments/{attachment_id}")
def delete_attachment(
    flow_id: str,
    attachment_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    flow = db.get(Flow, flow_id)
    if flow is None or flow.is_deleted:
        raise HTTPException(status_code=404, detail="流程不存在")
    item = (
        db.query(DocAttachment)
        .filter(DocAttachment.id == attachment_id, DocAttachment.flow_id == flow.id)
        .first()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="附件不存在")
    path = settings.upload_dir / "flows" / flow.id / "attachments" / item.stored_name
    if path.is_file():
        path.unlink(missing_ok=True)
    db.delete(item)
    write_audit(
        db,
        user=user,
        action="admin.flow.delete_attachment",
        target_type="flow",
        target_id=flow.id,
        detail={"name": item.original_name},
        ip=client_ip(request),
    )
    db.commit()
    return {"ok": True}
