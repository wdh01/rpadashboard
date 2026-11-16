from __future__ import annotations

from sqlalchemy.orm import Session

from ..config import settings
from ..models import Setting

DEFAULTS = {
    "portal_name": settings.app_name,
    "announcement": "",
    "run_retention_days": str(settings.run_retention_days),
    "allow_cancel_external": "true",
}


def ensure_defaults(db: Session) -> None:
    existing = {item.key for item in db.query(Setting).all()}
    changed = False
    for key, value in DEFAULTS.items():
        if key not in existing:
            db.add(Setting(key=key, value=value))
            changed = True
    if changed:
        db.commit()


def get_all(db: Session) -> dict[str, str]:
    data = dict(DEFAULTS)
    for item in db.query(Setting).all():
        data[item.key] = item.value
    return data


def get_value(db: Session, key: str, default: str = "") -> str:
    item = db.get(Setting, key)
    return item.value if item is not None else DEFAULTS.get(key, default)


def set_value(db: Session, key: str, value: str) -> None:
    item = db.get(Setting, key)
    if item is None:
        db.add(Setting(key=key, value=value))
    else:
        item.value = value


def runtime_settings(db: Session) -> dict:
    data = get_all(db)
    try:
        retention = int(data.get("run_retention_days", settings.run_retention_days))
    except (TypeError, ValueError):
        retention = settings.run_retention_days
    return {
        "portal_name": data.get("portal_name") or settings.app_name,
        "announcement": data.get("announcement") or "",
        "run_retention_days": retention,
        "allow_cancel_external": (data.get("allow_cancel_external", "true").lower() == "true"),
    }
