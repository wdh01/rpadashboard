from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.database import SessionLocal  # noqa: E402
from app.models import User  # noqa: E402
from app.security import hash_password  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="重置管理员密码")
    parser.add_argument("--username", default="admin")
    parser.add_argument("--password", required=True)
    args = parser.parse_args()

    if len(args.password) < 8:
        print("密码至少 8 位")
        return 1

    with SessionLocal() as db:
        user = db.query(User).filter(User.username == args.username).first()
        if user is None:
            print(f"账号不存在：{args.username}")
            return 1
        user.password_hash = hash_password(args.password)
        user.is_active = True
        user.must_change_password = True
        db.commit()
        print(f"已重置 {args.username} 的密码，下次登录需要修改密码。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
