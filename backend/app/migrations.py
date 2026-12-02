from __future__ import annotations

import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

logger = logging.getLogger("rpa_portal")

# 轻量增量迁移：SQLite 下 create_all 不会给已有表补字段。
# 表名、字段名、类型和默认值都是代码内常量，不来自外部输入。
_NEW_COLUMNS: dict[str, list[tuple[str, str, str]]] = {
    "executors": [("business_user_id", "VARCHAR(64)", "''")],
    "flows": [
        ("param_config", "TEXT", "'[]'"),
        ("run_tags", "TEXT", "'[]'"),
    ],
    "run_records": [("parameters_json", "TEXT", "'{}'")],
}


def ensure_schema(engine: Engine) -> None:
    """给旧库补齐新增字段，可重复执行。"""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    dialect = engine.dialect.name
    with engine.begin() as conn:
        for table, columns in _NEW_COLUMNS.items():
            if table not in existing_tables:
                continue
            current = {column["name"] for column in inspector.get_columns(table)}
            for name, column_type, default in columns:
                if name in current:
                    continue
                if dialect == "sqlite":
                    conn.execute(
                        text(
                            f"ALTER TABLE {table} ADD COLUMN {name} {column_type} "
                            f"NOT NULL DEFAULT {default}"
                        )
                    )
                else:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {column_type}"))
                    conn.execute(
                        text(f"UPDATE {table} SET {name} = {default} WHERE {name} IS NULL")
                    )
                logger.info("数据库升级：%s 增加字段 %s", table, name)
