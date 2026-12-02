from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import client_ip, require_admin
from ..models import Department, Executor, Flow, FlowPermission, RunRecord, SessionRecord, User
from ..schemas import (
    DepartmentCreate,
    DepartmentUpdate,
    ExecutorCreate,
    ExecutorUpdate,
    ResetPasswordRequest,
    UserCreate,
    UserFlowsUpdate,
    UserUpdate,
)
from ..security import hash_password
from ..services.audit import write_audit
from ..utils import to_iso, utcnow

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def _department_payload(item: Department) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "is_active": item.is_active,
        "user_count": len(item.users),
        "executor_count": len(item.executors),
        "created_at": to_iso(item.created_at),
    }


def _user_payload(item: User) -> dict:
    return {
        "id": item.id,
        "username": item.username,
        "display_name": item.display_name,
        "role": item.role,
        "is_active": item.is_active,
        "must_change_password": item.must_change_password,
        "department_id": item.department_id,
        "department_name": item.department.name if item.department is not None else "",
        "flow_ids": [permission.flow_id for permission in item.permissions],
        "last_login_at": to_iso(item.last_login_at),
        "created_at": to_iso(item.created_at),
    }


def _executor_payload(item: Executor) -> dict:
    return {
        "id": item.id,
        "department_id": item.department_id,
        "department_name": item.department.name if item.department is not None else "",
        "name": item.name,
        "business_user_id": item.business_user_id or "",
        "is_active": item.is_active,
        "sort_order": item.sort_order,
        "created_at": to_iso(item.created_at),
    }


# --------------------------------------------------------------- departments
@router.get("/departments")
def list_departments(db: Session = Depends(get_db)):
    items = db.query(Department).order_by(Department.id.asc()).all()
    return {"departments": [_department_payload(item) for item in items]}


@router.post("/departments")
def create_department(
    payload: DepartmentCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    name = payload.name.strip()
    if db.query(Department).filter(Department.name == name).first() is not None:
        raise HTTPException(status_code=409, detail="部门名称已存在")
    item = Department(name=name)
    db.add(item)
    write_audit(
        db,
        user=user,
        action="admin.department.create",
        target_type="department",
        target_id=name,
        ip=client_ip(request),
    )
    db.commit()
    db.refresh(item)
    return {"department": _department_payload(item)}


@router.patch("/departments/{department_id}")
def update_department(
    department_id: int,
    payload: DepartmentUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    item = db.get(Department, department_id)
    if item is None:
        raise HTTPException(status_code=404, detail="部门不存在")
    if payload.name is not None:
        name = payload.name.strip()
        exists = db.query(Department).filter(Department.name == name, Department.id != item.id).first()
        if exists is not None:
            raise HTTPException(status_code=409, detail="部门名称已存在")
        item.name = name
    if payload.is_active is not None:
        item.is_active = payload.is_active
    write_audit(
        db,
        user=user,
        action="admin.department.update",
        target_type="department",
        target_id=item.id,
        detail=payload.model_dump(exclude_none=True),
        ip=client_ip(request),
    )
    db.commit()
    db.refresh(item)
    return {"department": _department_payload(item)}


@router.delete("/departments/{department_id}")
def delete_department(
    department_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    item = db.get(Department, department_id)
    if item is None:
        raise HTTPException(status_code=404, detail="部门不存在")
    if item.users or item.executors:
        raise HTTPException(status_code=409, detail="该部门下还有账号或执行者，不能删除")
    write_audit(
        db,
        user=user,
        action="admin.department.delete",
        target_type="department",
        target_id=item.id,
        detail={"name": item.name},
        ip=client_ip(request),
    )
    db.delete(item)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------- users
@router.get("/users")
def list_users(
    db: Session = Depends(get_db),
    department_id: int | None = None,
    q: str | None = None,
):
    query = db.query(User).filter(User.role == "dept")
    if department_id is not None:
        query = query.filter(User.department_id == department_id)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter((User.username.like(like)) | (User.display_name.like(like)))
    items = query.order_by(User.id.asc()).all()
    return {"users": [_user_payload(item) for item in items]}


@router.post("/users")
def create_user(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    username = payload.username.strip()
    if db.query(User).filter(User.username == username).first() is not None:
        raise HTTPException(status_code=409, detail="用户名已存在")
    department = db.get(Department, payload.department_id)
    if department is None or not department.is_active:
        raise HTTPException(status_code=400, detail="部门不存在或已停用")

    item = User(
        username=username,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name.strip(),
        role="dept",
        department_id=department.id,
        is_active=True,
        must_change_password=True,
    )
    db.add(item)
    db.flush()

    if payload.flow_ids:
        valid_ids = {
            row[0]
            for row in db.query(Flow.id)
            .filter(Flow.id.in_(payload.flow_ids), Flow.is_deleted.is_(False))
            .all()
        }
        for flow_id in valid_ids:
            db.add(FlowPermission(user_id=item.id, flow_id=flow_id))

    write_audit(
        db,
        user=user,
        action="admin.user.create",
        target_type="user",
        target_id=item.id,
        detail={"username": username, "department": department.name, "flow_ids": payload.flow_ids},
        ip=client_ip(request),
    )
    db.commit()
    db.refresh(item)
    return {"user": _user_payload(item)}


@router.patch("/users/{user_id}")
def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    item = db.get(User, user_id)
    if item is None or item.role != "dept":
        raise HTTPException(status_code=404, detail="账号不存在")
    if payload.display_name is not None:
        item.display_name = payload.display_name.strip()
    if payload.department_id is not None:
        department = db.get(Department, payload.department_id)
        if department is None or not department.is_active:
            raise HTTPException(status_code=400, detail="部门不存在或已停用")
        item.department_id = department.id
    if payload.is_active is not None:
        item.is_active = payload.is_active
        if not payload.is_active:
            db.query(SessionRecord).filter(SessionRecord.user_id == item.id).delete(
                synchronize_session=False
            )
    write_audit(
        db,
        user=user,
        action="admin.user.update",
        target_type="user",
        target_id=item.id,
        detail=payload.model_dump(exclude_none=True),
        ip=client_ip(request),
    )
    db.commit()
    db.refresh(item)
    return {"user": _user_payload(item)}


@router.post("/users/{user_id}/reset-password")
def reset_password(
    user_id: int,
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    item = db.get(User, user_id)
    if item is None or item.role != "dept":
        raise HTTPException(status_code=404, detail="账号不存在")
    item.password_hash = hash_password(payload.password)
    item.must_change_password = True
    db.query(SessionRecord).filter(SessionRecord.user_id == item.id).delete(
        synchronize_session=False
    )
    write_audit(
        db,
        user=user,
        action="admin.user.reset_password",
        target_type="user",
        target_id=item.id,
        detail={"username": item.username},
        ip=client_ip(request),
    )
    db.commit()
    return {"ok": True}


@router.put("/users/{user_id}/flows")
def set_user_flows(
    user_id: int,
    payload: UserFlowsUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    item = db.get(User, user_id)
    if item is None or item.role != "dept":
        raise HTTPException(status_code=404, detail="账号不存在")
    valid_ids = {
        row[0]
        for row in db.query(Flow.id)
        .filter(Flow.id.in_(payload.flow_ids), Flow.is_deleted.is_(False))
        .all()
    } if payload.flow_ids else set()

    db.query(FlowPermission).filter(FlowPermission.user_id == item.id).delete(
        synchronize_session=False
    )
    for flow_id in valid_ids:
        db.add(FlowPermission(user_id=item.id, flow_id=flow_id))
    write_audit(
        db,
        user=user,
        action="admin.user.set_flows",
        target_type="user",
        target_id=item.id,
        detail={"username": item.username, "flow_ids": sorted(valid_ids)},
        ip=client_ip(request),
    )
    db.commit()
    db.refresh(item)
    return {"user": _user_payload(item)}


@router.delete("/users/{user_id}")
def disable_user(
    user_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    item = db.get(User, user_id)
    if item is None or item.role != "dept":
        raise HTTPException(status_code=404, detail="账号不存在")
    item.is_active = False
    db.query(SessionRecord).filter(SessionRecord.user_id == item.id).delete(
        synchronize_session=False
    )
    write_audit(
        db,
        user=user,
        action="admin.user.disable",
        target_type="user",
        target_id=item.id,
        detail={"username": item.username},
        ip=client_ip(request),
    )
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ executors
@router.get("/executors")
def list_executors(
    db: Session = Depends(get_db),
    department_id: int | None = None,
):
    query = db.query(Executor)
    if department_id is not None:
        query = query.filter(Executor.department_id == department_id)
    items = query.order_by(Executor.department_id.asc(), Executor.sort_order.asc(), Executor.name.asc()).all()
    return {"executors": [_executor_payload(item) for item in items]}


@router.post("/executors")
def create_executor(
    payload: ExecutorCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    department = db.get(Department, payload.department_id)
    if department is None or not department.is_active:
        raise HTTPException(status_code=400, detail="部门不存在或已停用")
    item = Executor(
        department_id=department.id,
        name=payload.name.strip(),
        business_user_id=payload.business_user_id.strip(),
        sort_order=payload.sort_order,
    )
    db.add(item)
    write_audit(
        db,
        user=user,
        action="admin.executor.create",
        target_type="executor",
        target_id=payload.name,
        detail={"department": department.name},
        ip=client_ip(request),
    )
    db.commit()
    db.refresh(item)
    return {"executor": _executor_payload(item)}


@router.patch("/executors/{executor_id}")
def update_executor(
    executor_id: int,
    payload: ExecutorUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    item = db.get(Executor, executor_id)
    if item is None:
        raise HTTPException(status_code=404, detail="执行者不存在")
    if payload.name is not None:
        item.name = payload.name.strip()
    if payload.business_user_id is not None:
        item.business_user_id = payload.business_user_id.strip()
    if payload.department_id is not None:
        department = db.get(Department, payload.department_id)
        if department is None or not department.is_active:
            raise HTTPException(status_code=400, detail="部门不存在或已停用")
        item.department_id = department.id
    if payload.is_active is not None:
        item.is_active = payload.is_active
    if payload.sort_order is not None:
        item.sort_order = payload.sort_order
    write_audit(
        db,
        user=user,
        action="admin.executor.update",
        target_type="executor",
        target_id=item.id,
        detail=payload.model_dump(exclude_none=True),
        ip=client_ip(request),
    )
    db.commit()
    db.refresh(item)
    return {"executor": _executor_payload(item)}


@router.delete("/executors/{executor_id}")
def delete_executor(
    executor_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    item = db.get(Executor, executor_id)
    if item is None:
        raise HTTPException(status_code=404, detail="执行者不存在")
    referenced = (
        db.query(RunRecord).filter(RunRecord.executor_id == item.id).first() is not None
    )
    write_audit(
        db,
        user=user,
        action="admin.executor.delete",
        target_type="executor",
        target_id=item.id,
        detail={"name": item.name, "soft": referenced},
        ip=client_ip(request),
    )
    if referenced:
        item.is_active = False
    else:
        db.delete(item)
    db.commit()
    return {"ok": True, "soft": referenced}
