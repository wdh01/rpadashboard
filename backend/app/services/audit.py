from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from ..models import AuditLog, User
from ..utils import json_safe


def write_audit(
    db: Session,
    *,
    user: User | None = None,
    username: str | None = None,
    action: str,
    target_type: str | None = None,
    target_id: str | int | None = None,
    detail: Any = None,
    ip: str | None = None,
    commit: bool = False,
) -> AuditLog:
    payload = None
    if detail is not None:
        try:
            payload = json.dumps(json_safe(detail), ensure_ascii=False, default=str)
        except Exception:
            payload = str(detail)
    log = AuditLog(
        user_id=user.id if user is not None else None,
        username=username or (user.username if user is not None else ""),
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        detail=payload,
        ip=ip,
    )
    db.add(log)
    if commit:
        db.commit()
    return log
