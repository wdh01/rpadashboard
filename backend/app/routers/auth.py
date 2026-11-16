from __future__ import annotations

import threading
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    client_ip,
    get_current_user,
    user_payload,
)
from ..models import SessionRecord, User
from ..schemas import ChangePasswordRequest, LoginRequest
from ..security import hash_password, new_token, sha256, verify_password
from ..utils import utcnow
from ..services.audit import write_audit

router = APIRouter(prefix="/api/auth", tags=["auth"])

_attempts: dict[str, list] = {}
_attempt_lock = threading.Lock()


def _rate_key(ip: str, username: str) -> str:
    return f"{ip}|{username.lower().strip()}"


def _check_rate(key: str) -> None:
    now = utcnow()
    window = timedelta(minutes=settings.login_lock_minutes)
    with _attempt_lock:
        attempts = [item for item in _attempts.get(key, []) if now - item < window]
        _attempts[key] = attempts
        if len(attempts) >= settings.login_max_attempts:
            raise HTTPException(
                status_code=429,
                detail=f"登录失败次数过多，请 {settings.login_lock_minutes} 分钟后再试",
            )


def _record_failure(key: str) -> None:
    with _attempt_lock:
        _attempts.setdefault(key, []).append(utcnow())


def _clear_failures(key: str) -> None:
    with _attempt_lock:
        _attempts.pop(key, None)


def _set_login_cookies(response: Response, session_token: str, csrf_token: str) -> None:
    max_age = settings.session_ttl_hours * 3600
    response.set_cookie(
        SESSION_COOKIE,
        session_token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
        max_age=max_age,
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token,
        httponly=False,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
        max_age=max_age,
    )


def _clear_login_cookies(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    key = _rate_key(ip, payload.username)
    _check_rate(key)

    user = db.query(User).filter(User.username == payload.username.strip()).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        _record_failure(key)
        write_audit(
            db,
            username=payload.username,
            action="auth.login_failed",
            target_type="user",
            target_id=payload.username,
            detail={"reason": "invalid_credentials"},
            ip=ip,
            commit=True,
        )
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    if not user.is_active:
        write_audit(
            db,
            user=user,
            action="auth.login_failed",
            detail={"reason": "disabled"},
            ip=ip,
            commit=True,
        )
        raise HTTPException(status_code=403, detail="账号已被禁用，请联系管理员")

    _clear_failures(key)

    token = new_token()
    csrf = new_token()
    session = SessionRecord(
        id=sha256(token),
        user_id=user.id,
        expires_at=utcnow() + timedelta(hours=settings.session_ttl_hours),
        ip=ip,
        user_agent=(request.headers.get("user-agent") or "")[:300],
    )
    db.add(session)
    user.last_login_at = utcnow()
    db.query(SessionRecord).filter(SessionRecord.expires_at <= utcnow()).delete(
        synchronize_session=False
    )
    write_audit(db, user=user, action="auth.login", ip=ip)
    db.commit()

    _set_login_cookies(response, token, csrf)
    return {"user": user_payload(user)}


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        record = db.get(SessionRecord, sha256(token))
        if record is not None:
            db.delete(record)
    write_audit(db, user=user, action="auth.logout", ip=client_ip(request))
    db.commit()
    _clear_login_cookies(response)
    return {"ok": True}


@router.get("/me")
def me(response: Response, request: Request, user: User = Depends(get_current_user)):
    if not request.cookies.get(CSRF_COOKIE):
        response.set_cookie(
            CSRF_COOKIE,
            new_token(),
            httponly=False,
            samesite="lax",
            secure=settings.cookie_secure,
            path="/",
            max_age=settings.session_ttl_hours * 3600,
        )
    flow_count: Any = None
    if user.role == "dept":
        flow_count = len([item for item in user.permissions if item.flow and not item.flow.is_deleted])
    return {"user": user_payload(user), "flow_count": flow_count}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not verify_password(payload.old_password, user.password_hash):
        raise HTTPException(status_code=400, detail="当前密码不正确")
    if payload.old_password == payload.new_password:
        raise HTTPException(status_code=400, detail="新密码不能与当前密码相同")

    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False

    token = request.cookies.get(SESSION_COOKIE)
    current_session = sha256(token) if token else None
    query = db.query(SessionRecord).filter(SessionRecord.user_id == user.id)
    if current_session:
        query = query.filter(SessionRecord.id != current_session)
    query.delete(synchronize_session=False)

    write_audit(db, user=user, action="auth.change_password", ip=client_ip(request))
    db.commit()
    return {"ok": True}
