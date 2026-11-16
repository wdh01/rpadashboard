from __future__ import annotations

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import SessionRecord, User
from .security import sha256
from .utils import utcnow

SESSION_COOKIE = "rpa_session"
CSRF_COOKIE = "rpa_csrf"

PASSWORD_CHANGE_ALLOWED_PATHS = {
    "/api/auth/me",
    "/api/auth/change-password",
    "/api/auth/logout",
}


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")

    record = db.get(SessionRecord, sha256(token))
    if record is None or record.expires_at <= utcnow():
        if record is not None:
            db.delete(record)
            db.commit()
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")

    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="账号已被禁用或不存在")

    if user.must_change_password and request.url.path not in PASSWORD_CHANGE_ALLOWED_PATHS:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "password_change_required",
                "message": "首次登录请先修改初始密码",
            },
        )
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user


def user_payload(user: User) -> dict:
    department = user.department
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name or user.username,
        "role": user.role,
        "is_active": user.is_active,
        "must_change_password": user.must_change_password,
        "department": (
            {"id": department.id, "name": department.name} if department is not None else None
        ),
        "last_login_at": user.last_login_at.isoformat(timespec="seconds") + "Z"
        if user.last_login_at
        else None,
    }


def cookie_settings() -> dict:
    return {
        "httponly": True,
        "samesite": "lax",
        "secure": settings.cookie_secure,
        "path": "/",
        "max_age": settings.session_ttl_hours * 3600,
    }
