from __future__ import annotations

import threading
import time
from datetime import date, datetime, time as dt_time, timedelta
from decimal import Decimal
from typing import Any
from urllib.parse import quote_plus

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine

from .config import settings


class TaskDBError(Exception):
    def __init__(self, message: str, detail: Any = None):
        super().__init__(message)
        self.message = message
        self.detail = detail


class TaskDBDuplicateKey(TaskDBError):
    """主键对应多条记录，无法安全地更新或删除。"""


SYSTEM_SCHEMAS = {"information_schema", "mysql", "performance_schema", "sys"}

_engine: Engine | None = None
_write_engine: Engine | None = None
_engine_lock = threading.Lock()


def _build_url() -> str:
    user = quote_plus(settings.task_db_user)
    password = quote_plus(settings.task_db_password)
    host = settings.task_db_host
    port = settings.task_db_port
    charset = quote_plus(settings.task_db_charset or "utf8mb4")
    # 不绑定默认库，查询时使用 `database`.`table` 全限定名
    return f"mysql+pymysql://{user}:{password}@{host}:{port}/?charset={charset}"


def _on_connect(dbapi_connection, connection_record) -> None:  # noqa: ARG001
    cursor = dbapi_connection.cursor()
    try:
        try:
            cursor.execute("SET SESSION TRANSACTION READ ONLY")
        except Exception:
            pass
        try:
            timeout_ms = max(1000, int(settings.task_db_query_timeout_ms))
            cursor.execute(f"SET SESSION MAX_EXECUTION_TIME={timeout_ms}")
        except Exception:
            pass
    finally:
        cursor.close()


def _create_engine(*, read_only: bool) -> Engine:
    engine = create_engine(
        _build_url(),
        pool_pre_ping=True,
        pool_recycle=1800,
        pool_size=5,
        max_overflow=2,
        connect_args={
            "connect_timeout": max(1, int(settings.task_db_connect_timeout)),
            "read_timeout": max(1, int(settings.task_db_read_timeout)),
            "write_timeout": max(1, int(settings.task_db_read_timeout)),
        },
    )
    if read_only:
        event.listen(engine, "connect", _on_connect)
    return engine


def get_engine() -> Engine:
    global _engine
    if not settings.task_db_configured:
        raise TaskDBError("未配置执行数据库，请在 backend/.env 填写 TASK_DB_* 配置")
    with _engine_lock:
        if _engine is None:
            _engine = _create_engine(read_only=True)
        return _engine


def get_write_engine() -> Engine:
    global _write_engine
    if not settings.task_db_configured:
        raise TaskDBError("未配置执行数据库，请在 backend/.env 填写 TASK_DB_* 配置")
    with _engine_lock:
        if _write_engine is None:
            _write_engine = _create_engine(read_only=False)
        return _write_engine


def dispose_engine() -> None:
    global _engine, _write_engine
    with _engine_lock:
        if _engine is not None:
            _engine.dispose()
            _engine = None
        if _write_engine is not None:
            _write_engine.dispose()
            _write_engine = None


def quote_identifier(name: str) -> str:
    if not isinstance(name, str) or not name or "\x00" in name or "`" in name:
        raise TaskDBError("数据库标识符不合法")
    return f"`{name}`"


def table_ref(database: str, table: str) -> str:
    return f"{quote_identifier(database)}.{quote_identifier(table)}"


def fetch_all(sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    try:
        engine = get_engine()
        with engine.connect() as conn:
            rows = conn.execute(text(sql), params or {}).mappings().all()
        return [dict(row) for row in rows]
    except TaskDBError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise TaskDBError("执行数据库查询失败", str(exc)) from exc


def fetch_one(sql: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
    rows = fetch_all(sql, params)
    return rows[0] if rows else None


def _select_columns_sql(columns: list[str]) -> str:
    if not columns:
        raise TaskDBError("没有可查询的字段")
    return ", ".join(quote_identifier(item) for item in columns)


def update_row(
    database: str,
    table: str,
    key_column: str,
    key: str,
    values: dict[str, Any],
    select_columns: list[str],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """在事务中锁定并更新单条记录，返回更新前/后的行。"""
    if not values:
        raise TaskDBError("没有需要更新的字段")
    ref = table_ref(database, table)
    key_col = quote_identifier(key_column)
    columns = list(dict.fromkeys([key_column, *select_columns, *values.keys()]))
    select_sql = _select_columns_sql(columns)
    params: dict[str, Any] = {"__record_key": key}
    set_parts = []
    for index, (name, value) in enumerate(values.items()):
        param = f"__value_{index}"
        set_parts.append(f"{quote_identifier(name)} = :{param}")
        params[param] = value
    set_sql = ", ".join(set_parts)
    try:
        with get_write_engine().begin() as conn:
            rows = conn.execute(
                text(
                    f"SELECT {select_sql} FROM {ref} "
                    f"WHERE {key_col} = :__record_key LIMIT 2 FOR UPDATE"
                ),
                {"__record_key": key},
            ).mappings().all()
            if not rows:
                return None, None
            if len(rows) > 1:
                raise TaskDBDuplicateKey("主键对应多条记录，无法修改")
            before = dict(rows[0])
            conn.execute(
                text(f"UPDATE {ref} SET {set_sql} WHERE {key_col} = :__record_key"),
                params,
            )
            after_row = conn.execute(
                text(f"SELECT {select_sql} FROM {ref} WHERE {key_col} = :__record_key"),
                {"__record_key": key},
            ).mappings().first()
            return before, dict(after_row) if after_row else None
    except TaskDBDuplicateKey:
        raise
    except TaskDBError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise TaskDBError("执行数据库更新失败", str(exc)) from exc


def delete_row(
    database: str,
    table: str,
    key_column: str,
    key: str,
    select_columns: list[str],
) -> dict[str, Any] | None:
    """在事务中锁定并删除单条记录，返回删除前的行。"""
    ref = table_ref(database, table)
    key_col = quote_identifier(key_column)
    columns = list(dict.fromkeys([key_column, *select_columns]))
    select_sql = _select_columns_sql(columns)
    try:
        with get_write_engine().begin() as conn:
            rows = conn.execute(
                text(
                    f"SELECT {select_sql} FROM {ref} "
                    f"WHERE {key_col} = :__record_key LIMIT 2 FOR UPDATE"
                ),
                {"__record_key": key},
            ).mappings().all()
            if not rows:
                return None
            if len(rows) > 1:
                raise TaskDBDuplicateKey("主键对应多条记录，无法删除")
            before = dict(rows[0])
            conn.execute(
                text(f"DELETE FROM {ref} WHERE {key_col} = :__record_key"),
                {"__record_key": key},
            )
            return before
    except TaskDBDuplicateKey:
        raise
    except TaskDBError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise TaskDBError("执行数据库删除失败", str(exc)) from exc


def serialize_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, dt_time):
        return value.strftime("%H:%M:%S")
    if isinstance(value, timedelta):
        total = int(value.total_seconds())
        return f"{total // 3600:02d}:{(total % 3600) // 60:02d}:{total % 60:02d}"
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"<binary {len(bytes(value))} bytes>"
    return value


def serialize_row(row: dict[str, Any]) -> dict[str, Any]:
    return {key: serialize_value(value) for key, value in row.items()}


def test_connection() -> dict[str, Any]:
    started = time.perf_counter()
    row = fetch_one("SELECT VERSION() AS version")
    latency_ms = int((time.perf_counter() - started) * 1000)
    return {
        "ok": True,
        "version": (row or {}).get("version") or "",
        "latency_ms": latency_ms,
        "host": settings.task_db_host,
        "port": settings.task_db_port,
        "user": settings.task_db_user,
    }


def list_databases() -> list[str]:
    rows = fetch_all(
        "SELECT SCHEMA_NAME AS name FROM information_schema.SCHEMATA ORDER BY SCHEMA_NAME"
    )
    return [row["name"] for row in rows if row.get("name") not in SYSTEM_SCHEMAS]


def list_tables(database: str) -> list[dict[str, Any]]:
    quote_identifier(database)
    rows = fetch_all(
        """
        SELECT TABLE_NAME AS name, TABLE_COMMENT AS comment
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = :database AND TABLE_TYPE = 'BASE TABLE'
        ORDER BY TABLE_NAME
        """,
        {"database": database},
    )
    return [
        {"name": row.get("name") or "", "comment": row.get("comment") or ""}
        for row in rows
    ]


def list_columns(database: str, table: str) -> list[dict[str, Any]]:
    quote_identifier(database)
    quote_identifier(table)
    rows = fetch_all(
        """
        SELECT COLUMN_NAME AS name,
               DATA_TYPE AS data_type,
               COLUMN_TYPE AS column_type,
               IS_NULLABLE AS is_nullable,
               COLUMN_DEFAULT AS column_default,
               CHARACTER_MAXIMUM_LENGTH AS character_maximum_length,
               COLUMN_COMMENT AS comment,
               COLUMN_KEY AS column_key,
               EXTRA AS extra
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = :database AND TABLE_NAME = :table
        ORDER BY ORDINAL_POSITION
        """,
        {"database": database, "table": table},
    )
    return [
        {
            "name": row.get("name") or "",
            "data_type": (row.get("data_type") or "").lower(),
            "column_type": row.get("column_type") or "",
            "is_nullable": (row.get("is_nullable") or "").upper() == "YES",
            "column_default": row.get("column_default"),
            "character_maximum_length": row.get("character_maximum_length"),
            "comment": row.get("comment") or "",
            "column_key": row.get("column_key") or "",
            "extra": row.get("extra") or "",
        }
        for row in rows
    ]


def distinct_values(
    database: str,
    table: str,
    column: str,
    limit: int = 50,
) -> list[Any]:
    ref = table_ref(database, table)
    col = quote_identifier(column)
    safe_limit = max(1, min(int(limit), 200))
    rows = fetch_all(
        f"SELECT DISTINCT {col} AS value FROM {ref} "
        f"WHERE {col} IS NOT NULL ORDER BY {col} LIMIT :limit",
        {"limit": safe_limit},
    )
    return [serialize_value(row.get("value")) for row in rows]


def database_exists(database: str) -> bool:
    row = fetch_one(
        "SELECT 1 AS ok FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = :database LIMIT 1",
        {"database": database},
    )
    return row is not None


def table_exists(database: str, table: str) -> bool:
    row = fetch_one(
        """
        SELECT 1 AS ok
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = :database AND TABLE_NAME = :table
        LIMIT 1
        """,
        {"database": database, "table": table},
    )
    return row is not None
