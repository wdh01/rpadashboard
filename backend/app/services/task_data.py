from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy.orm import Session

from .. import taskdb
from ..models import FlowTaskSource
from ..utils import to_iso
from ..taskdb import TaskDBDuplicateKey, TaskDBError

DISPLAY_TYPES = {"text", "number", "date", "datetime", "tag", "long_text", "boolean"}
FILTER_TYPES = {"text", "select", "date_range", "number_range"}
ALIGN_TYPES = {"left", "center", "right"}
MAX_COLUMNS = 50
MAX_PAGE_SIZE = 100
MAX_EXPORT_ROWS = 10000
MAX_SEARCH_LENGTH = 100

INTEGER_TYPES = {"tinyint", "smallint", "mediumint", "int", "integer", "bigint", "bit", "year"}
DECIMAL_TYPES = {"decimal", "numeric"}
FLOAT_TYPES = {"float", "double", "real"}
TEXT_TYPES = {"char", "varchar", "tinytext", "text", "mediumtext", "longtext", "enum", "set", "json"}
DATE_TYPES = {"date"}
DATETIME_TYPES = {"datetime", "timestamp"}
BINARY_TYPES = {"binary", "varbinary", "tinyblob", "blob", "mediumblob", "longblob"}


class TaskDataError(Exception):
    def __init__(self, message: str, *, code: str = "task_data_error", status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


def _loads_columns(source: FlowTaskSource) -> list[dict[str, Any]]:
    try:
        value = json.loads(source.columns_json or "[]")
    except Exception as exc:  # noqa: BLE001
        raise TaskDataError("执行数据字段配置损坏", code="task_source_invalid", status_code=409) from exc
    if not isinstance(value, list):
        raise TaskDataError("执行数据字段配置损坏", code="task_source_invalid", status_code=409)
    return [item for item in value if isinstance(item, dict)]


def get_columns(source: FlowTaskSource) -> list[dict[str, Any]]:
    return _loads_columns(source)


def get_source(db: Session, flow_id: str) -> FlowTaskSource | None:
    return (
        db.query(FlowTaskSource)
        .filter(FlowTaskSource.flow_id == flow_id)
        .first()
    )


def _display_type(column: dict[str, Any]) -> str:
    """有值映射的数字字段按标签展示，兼容历史配置。"""
    display_type = str(column.get("type") or "text")
    if display_type == "number" and (column.get("value_map") or {}):
        return "tag"
    return display_type


def source_payload(source: FlowTaskSource | None) -> dict[str, Any]:
    if source is None:
        return {"configured": False}
    columns = []
    for item in _loads_columns(source):
        normalized = dict(item)
        normalized["type"] = _display_type(normalized)
        columns.append(normalized)
    return {
        "configured": True,
        "id": source.id,
        "flow_id": source.flow_id,
        "display_name": source.display_name or source.table_name,
        "database_name": source.database_name,
        "table_name": source.table_name,
        "key_column": source.key_column,
        "default_order_column": source.default_order_column,
        "default_order_direction": source.default_order_direction,
        "columns": columns,
        "page_size": source.page_size,
        "is_enabled": source.is_enabled,
        "updated_at": to_iso(source.updated_at),
    }


def _normalize_value_map(value: Any) -> dict[str, dict[str, str]]:
    if value in (None, ""):
        return {}
    if not isinstance(value, dict):
        raise TaskDataError("值映射格式不正确")
    result: dict[str, dict[str, str]] = {}
    for raw_key, raw_item in value.items():
        key = str(raw_key)
        if isinstance(raw_item, dict):
            label = str(raw_item.get("label") or "").strip()
            tag_type = str(raw_item.get("type") or "info").strip().lower()
        else:
            label = str(raw_item or "").strip()
            tag_type = "info"
        if not label:
            continue
        if tag_type not in {"primary", "success", "warning", "info", "danger"}:
            tag_type = "info"
        result[key] = {"label": label, "type": tag_type}
    return result


def validate_config(config: dict[str, Any], *, check_db: bool = True) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """校验并规范化管理员提交的配置，返回 (规范化配置, 字段元数据)。"""
    database = str(config.get("database_name") or "").strip()
    table = str(config.get("table_name") or "").strip()
    key_column = str(config.get("key_column") or "").strip()
    if not database:
        raise TaskDataError("请选择数据库")
    if not table:
        raise TaskDataError("请选择数据表")
    if not key_column:
        raise TaskDataError("请选择主键字段")

    raw_columns = config.get("columns") or []
    if not isinstance(raw_columns, list) or not raw_columns:
        raise TaskDataError("请至少配置一个显示字段")
    if len(raw_columns) > MAX_COLUMNS:
        raise TaskDataError(f"最多只能配置 {MAX_COLUMNS} 个字段")

    meta: list[dict[str, Any]] = []
    meta_map: dict[str, dict[str, Any]] = {}
    if check_db:
        try:
            if not taskdb.database_exists(database):
                raise TaskDataError(f"数据库不存在：{database}")
            if not taskdb.table_exists(database, table):
                raise TaskDataError(f"数据表不存在：{database}.{table}")
            meta = taskdb.list_columns(database, table)
        except TaskDBError as exc:
            raise TaskDataError(f"读取数据表结构失败：{exc.detail or exc.message}") from exc
        meta_map = {str(item["name"]): item for item in meta}
        if key_column not in meta_map:
            raise TaskDataError(f"主键字段不存在：{key_column}")

    normalized_columns: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in raw_columns:
        if not isinstance(raw, dict):
            raise TaskDataError("字段配置格式不正确")
        column = str(raw.get("column") or "").strip()
        if not column:
            raise TaskDataError("存在空的字段名")
        if column in seen:
            raise TaskDataError(f"字段重复：{column}")
        seen.add(column)
        if check_db and column not in meta_map:
            raise TaskDataError(f"字段不存在：{column}")

        alias = str(raw.get("alias") or "").strip() or column
        display_type = str(raw.get("type") or "text").strip().lower()
        if display_type not in DISPLAY_TYPES:
            display_type = "text"
        align = str(raw.get("align") or "left").strip().lower()
        if align not in ALIGN_TYPES:
            align = "left"
        filter_type = raw.get("filter_type")
        filter_type = str(filter_type).strip().lower() if filter_type else None
        if filter_type and filter_type not in FILTER_TYPES:
            filter_type = None

        width_raw = raw.get("width")
        try:
            width = int(width_raw) if width_raw not in (None, "") else None
        except (TypeError, ValueError):
            width = None
        if width is not None:
            width = max(40, min(width, 800))

        try:
            order = int(raw.get("order") or 0)
        except (TypeError, ValueError):
            order = 0

        value_map = _normalize_value_map(raw.get("value_map"))
        # 数字字段设置了值映射时，业务端按标签展示（例如 status: 0/1）
        if display_type == "number" and value_map:
            display_type = "tag"

        normalized_columns.append(
            {
                "column": column,
                "alias": alias[:100],
                "visible_list": bool(raw.get("visible_list", True)),
                "visible_detail": bool(raw.get("visible_detail", True)),
                "order": order,
                "width": width,
                "align": align,
                "type": display_type,
                "value_map": value_map,
                "empty_text": str(raw.get("empty_text") or "—")[:50],
                "searchable": bool(raw.get("searchable", False)),
                "filterable": bool(raw.get("filterable", False)),
                "filter_type": filter_type,
                "sortable": bool(raw.get("sortable", False)),
                "editable": bool(raw.get("editable", False)) and column != key_column,
            }
        )

    normalized_columns.sort(key=lambda item: (int(item.get("order") or 0), str(item.get("column"))))
    if not any(item["visible_list"] for item in normalized_columns):
        raise TaskDataError("请至少选择一个“列表显示”字段")
    if not any(item["visible_detail"] for item in normalized_columns):
        raise TaskDataError("请至少选择一个“详情显示”字段")

    default_order_column = str(config.get("default_order_column") or "").strip() or None
    if default_order_column:
        if check_db and default_order_column not in meta_map:
            raise TaskDataError(f"默认排序字段不存在：{default_order_column}")
        configured_names = {item["column"] for item in normalized_columns}
        if default_order_column not in configured_names and default_order_column != key_column:
            raise TaskDataError("默认排序字段必须在已配置字段中")

    direction = str(config.get("default_order_direction") or "desc").strip().lower()
    if direction not in {"asc", "desc"}:
        direction = "desc"

    try:
        page_size = int(config.get("page_size") or 20)
    except (TypeError, ValueError):
        page_size = 20
    page_size = max(1, min(page_size, MAX_PAGE_SIZE))

    normalized = {
        "display_name": str(config.get("display_name") or "").strip()[:100] or table,
        "database_name": database,
        "table_name": table,
        "key_column": key_column,
        "default_order_column": default_order_column,
        "default_order_direction": direction,
        "columns": normalized_columns,
        "page_size": page_size,
        "is_enabled": bool(config.get("is_enabled", True)),
    }
    return normalized, meta


def build_meta(source: FlowTaskSource) -> dict[str, Any]:
    columns = _loads_columns(source)
    list_columns = [item for item in columns if item.get("visible_list", True)]
    detail_columns = [item for item in columns if item.get("visible_detail", True)]
    edit_columns = [
        item
        for item in columns
        if item.get("editable") and item.get("column") != source.key_column
    ]

    def public(item: dict[str, Any]) -> dict[str, Any]:
        return {
            "column": item.get("column") or "",
            "alias": item.get("alias") or item.get("column") or "",
            "type": _display_type(item),
            "width": item.get("width"),
            "align": item.get("align") or "left",
            "value_map": item.get("value_map") or {},
            "empty_text": item.get("empty_text") or "—",
            "sortable": bool(item.get("sortable")),
            "editable": bool(item.get("editable")) and item.get("column") != source.key_column,
        }

    filters = []
    for item in columns:
        if not item.get("filterable"):
            continue
        filter_type = item.get("filter_type") or "text"
        options = []
        if filter_type == "select":
            options = [
                {"value": str(key), "label": str(value.get("label") or key)}
                for key, value in (item.get("value_map") or {}).items()
            ]
        filters.append(
            {
                "column": item.get("column") or "",
                "alias": item.get("alias") or item.get("column") or "",
                "filter_type": filter_type,
                "options": options,
            }
        )

    return {
        "configured": True,
        "flow_id": source.flow_id,
        "display_name": source.display_name or source.table_name,
        "key_column": source.key_column,
        "list_columns": [public(item) for item in list_columns],
        "detail_columns": [public(item) for item in detail_columns],
        "edit_columns": [public(item) for item in edit_columns],
        "filters": filters,
        "search_enabled": any(bool(item.get("searchable")) for item in columns),
        "can_delete": True,
        "page_size": source.page_size,
        "default_order": {
            "column": source.default_order_column or source.key_column,
            "direction": source.default_order_direction or "desc",
        },
    }


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _parse_positive_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(parsed, maximum))


def _parse_date(value: str, label: str) -> datetime:
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError as exc:
        raise TaskDataError(f"{label}格式应为 YYYY-MM-DD") from exc


def _build_conditions(
    source: FlowTaskSource,
    columns: list[dict[str, Any]],
    query_params: Any,
) -> tuple[list[str], dict[str, Any]]:
    conditions: list[str] = []
    params: dict[str, Any] = {}

    searchable = [item for item in columns if item.get("searchable")]
    q = str(query_params.get("q") or "").strip()
    if q:
        if len(q) > MAX_SEARCH_LENGTH:
            raise TaskDataError(f"搜索内容不能超过 {MAX_SEARCH_LENGTH} 个字符")
        if not searchable:
            raise TaskDataError("该流程未配置可搜索字段")
        like = f"%{_escape_like(q)}%"
        parts = []
        for index, item in enumerate(searchable):
            key = f"q{index}"
            parts.append(f"{taskdb.quote_identifier(item['column'])} LIKE :{key}")
            params[key] = like
        conditions.append("(" + " OR ".join(parts) + ")")

    filterable = {item.get("column"): item for item in columns if item.get("filterable")}
    allowed_keys: set[str] = set()
    for column, item in filterable.items():
        allowed_keys.add(f"filter_{column}")
        if item.get("filter_type") in {"date_range", "number_range"}:
            allowed_keys.add(f"filter_{column}_from")
            allowed_keys.add(f"filter_{column}_to")
    for key in query_params.keys():
        if key.startswith("filter_") and key not in allowed_keys:
            raise TaskDataError(f"不支持的筛选条件：{key}")

    for index, (column, item) in enumerate(filterable.items()):
        quoted = taskdb.quote_identifier(column)
        filter_type = item.get("filter_type") or "text"
        if filter_type in {"date_range", "number_range"}:
            raw_from = str(query_params.get(f"filter_{column}_from") or "").strip()
            raw_to = str(query_params.get(f"filter_{column}_to") or "").strip()
            if not raw_from and not raw_to:
                continue
            if filter_type == "date_range":
                if raw_from:
                    start = _parse_date(raw_from, item.get("alias") or column)
                    params[f"f{index}_from"] = start.strftime("%Y-%m-%d 00:00:00")
                    conditions.append(f"{quoted} >= :f{index}_from")
                if raw_to:
                    end = _parse_date(raw_to, item.get("alias") or column) + timedelta(days=1)
                    params[f"f{index}_to"] = end.strftime("%Y-%m-%d 00:00:00")
                    conditions.append(f"{quoted} < :f{index}_to")
            else:
                if raw_from:
                    _ensure_decimal(raw_from, item.get("alias") or column)
                    params[f"f{index}_from"] = raw_from
                    conditions.append(f"{quoted} >= :f{index}_from")
                if raw_to:
                    _ensure_decimal(raw_to, item.get("alias") or column)
                    params[f"f{index}_to"] = raw_to
                    conditions.append(f"{quoted} <= :f{index}_to")
        else:
            raw_value = str(query_params.get(f"filter_{column}") or "").strip()
            if not raw_value:
                continue
            params[f"f{index}"] = raw_value
            if filter_type == "select":
                conditions.append(f"{quoted} = :f{index}")
            else:
                params[f"f{index}"] = f"%{_escape_like(raw_value)}%"
                conditions.append(f"{quoted} LIKE :f{index}")

    return conditions, params


def _ensure_decimal(value: str, label: str) -> None:
    try:
        Decimal(value)
    except (InvalidOperation, ValueError) as exc:
        raise TaskDataError(f"{label}应为数字") from exc


def _resolve_order(
    source: FlowTaskSource,
    columns: list[dict[str, Any]],
    query_params: Any,
) -> tuple[str, str]:
    sortable = {item.get("column"): item for item in columns if item.get("sortable")}
    requested = str(query_params.get("order_by") or "").strip()
    direction = str(query_params.get("order_dir") or "").strip().lower()
    if requested:
        if requested not in sortable:
            raise TaskDataError("不支持按该字段排序")
        column = requested
    else:
        column = source.default_order_column or source.key_column
    if direction not in {"asc", "desc"}:
        direction = source.default_order_direction or "desc"
    return column, direction


def _select_columns(source: FlowTaskSource, columns: list[dict[str, Any]], *, for_list: bool) -> list[str]:
    selected: list[str] = []
    for item in columns:
        visible = item.get("visible_list") if for_list else item.get("visible_detail")
        if visible:
            selected.append(str(item["column"]))
    if source.key_column not in selected:
        selected.append(source.key_column)
    return selected


def _query_page(
    source: FlowTaskSource,
    columns: list[dict[str, Any]],
    query_params: Any,
    *,
    for_list: bool,
    limit_override: int | None = None,
    offset_override: int | None = None,
    order_override: tuple[str, str] | None = None,
) -> tuple[list[dict[str, Any]], int]:
    selected = _select_columns(source, columns, for_list=for_list)
    conditions, params = _build_conditions(source, columns, query_params)
    where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    ref = taskdb.table_ref(source.database_name, source.table_name)

    order_column, order_dir = order_override or _resolve_order(source, columns, query_params)
    order_parts = [f"{taskdb.quote_identifier(order_column)} {order_dir.upper()}"]
    if order_column != source.key_column:
        order_parts.append(f"{taskdb.quote_identifier(source.key_column)} ASC")
    order_sql = " ORDER BY " + ", ".join(order_parts)

    page = _parse_positive_int(query_params.get("page"), 1, 1, 1_000_000)
    page_size = _parse_positive_int(
        query_params.get("page_size"),
        max(1, min(int(source.page_size or 20), MAX_PAGE_SIZE)),
        1,
        MAX_PAGE_SIZE,
    )
    limit = limit_override if limit_override is not None else page_size
    offset = offset_override if offset_override is not None else (page - 1) * page_size

    count_row = taskdb.fetch_one(f"SELECT COUNT(*) AS total FROM {ref}{where}", params)
    total = int((count_row or {}).get("total") or 0)

    select_sql = (
        "SELECT " + ", ".join(taskdb.quote_identifier(item) for item in selected)
        + f" FROM {ref}{where}{order_sql} LIMIT :__limit OFFSET :__offset"
    )
    query_params_with_limit = dict(params)
    query_params_with_limit["__limit"] = int(limit)
    query_params_with_limit["__offset"] = int(offset)
    rows = taskdb.fetch_all(select_sql, query_params_with_limit)
    return [taskdb.serialize_row(row) for row in rows], total


def list_rows(source: FlowTaskSource, columns: list[dict[str, Any]], query_params: Any) -> dict[str, Any]:
    rows, total = _query_page(source, columns, query_params, for_list=True)
    for row in rows:
        row["__key"] = row.get(source.key_column)
    page = _parse_positive_int(query_params.get("page"), 1, 1, 1_000_000)
    page_size = _parse_positive_int(
        query_params.get("page_size"),
        max(1, min(int(source.page_size or 20), MAX_PAGE_SIZE)),
        1,
        MAX_PAGE_SIZE,
    )
    return {
        "items": rows,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def get_detail(source: FlowTaskSource, columns: list[dict[str, Any]], key: str) -> dict[str, Any]:
    key = str(key or "").strip()
    if not key:
        raise TaskDataError("缺少记录主键", status_code=400)
    selected = _select_columns(source, columns, for_list=False)
    for item in columns:
        name = str(item.get("column") or "")
        if item.get("editable") and name and name != source.key_column and name not in selected:
            selected.append(name)
    ref = taskdb.table_ref(source.database_name, source.table_name)
    sql = (
        "SELECT " + ", ".join(taskdb.quote_identifier(item) for item in selected)
        + f" FROM {ref} WHERE {taskdb.quote_identifier(source.key_column)} = :key LIMIT 2"
    )
    rows = taskdb.fetch_all(sql, {"key": key})
    if not rows:
        raise TaskDataError("记录不存在", code="task_data_not_found", status_code=404)
    item = taskdb.serialize_row(rows[0])
    item["__key"] = item.get(source.key_column)
    warning = "该主键对应多条记录，当前仅显示第一条" if len(rows) > 1 else ""
    return {"item": item, "key": key, "warning": warning}


def export_rows(
    source: FlowTaskSource,
    columns: list[dict[str, Any]],
    query_params: Any,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    list_columns = [item for item in columns if item.get("visible_list")]
    order_column, order_dir = _resolve_order(source, columns, query_params)
    rows, _ = _query_page(
        source,
        columns,
        query_params,
        for_list=True,
        limit_override=MAX_EXPORT_ROWS + 1,
        offset_override=0,
        order_override=(order_column, order_dir),
    )
    if len(rows) > MAX_EXPORT_ROWS:
        raise TaskDataError(f"导出数据超过 {MAX_EXPORT_ROWS} 条，请先缩小筛选范围")
    return list_columns, rows


def preview(source_config: dict[str, Any], columns_meta: list[dict[str, Any]], limit: int = 5) -> dict[str, Any]:
    """按草稿配置查询前几行，不落库。"""
    database = str(source_config["database_name"])
    table = str(source_config["table_name"])
    key_column = str(source_config["key_column"])
    columns = list(source_config.get("columns") or [])
    visible = [item for item in columns if item.get("visible_list")]
    if not visible:
        visible = columns[:8]
    selected: list[str] = [item["column"] for item in visible]
    if key_column not in selected:
        selected.append(key_column)

    ref = taskdb.table_ref(database, table)
    order_column = source_config.get("default_order_column") or key_column
    order_dir = str(source_config.get("default_order_direction") or "desc").upper()
    if order_dir not in {"ASC", "DESC"}:
        order_dir = "DESC"
    sql = (
        "SELECT " + ", ".join(taskdb.quote_identifier(item) for item in selected)
        + f" FROM {ref} ORDER BY {taskdb.quote_identifier(order_column)} {order_dir}"
        + " LIMIT :limit"
    )
    rows = taskdb.fetch_all(sql, {"limit": max(1, min(int(limit), 20))})
    serialized = [taskdb.serialize_row(row) for row in rows]
    for row in serialized:
        row["__key"] = row.get(key_column)

    meta_map = {str(item.get("name")): item for item in columns_meta}
    return {
        "columns": [
            {
                "column": item["column"],
                "alias": item.get("alias") or item["column"],
                "type": _display_type(item),
                "width": item.get("width"),
                "align": item.get("align") or "left",
                "value_map": item.get("value_map") or {},
                "empty_text": item.get("empty_text") or "—",
                "source_column": meta_map.get(item["column"], {}),
            }
            for item in visible
        ],
        "rows": serialized,
    }


def _validated_key(key: str) -> str:
    value = str(key or "").strip()
    if not value:
        raise TaskDataError("缺少记录主键")
    if len(value) > 255:
        raise TaskDataError("记录主键过长")
    return value


def _coerce_value(meta: dict[str, Any], value: Any, label: str) -> Any:
    data_type = str(meta.get("data_type") or "").lower()
    nullable = bool(meta.get("is_nullable"))
    max_length = meta.get("character_maximum_length")
    try:
        max_length = int(max_length) if max_length not in (None, "") else None
    except (TypeError, ValueError):
        max_length = None

    if value is None or (isinstance(value, str) and value == ""):
        if nullable:
            return None
        if data_type in TEXT_TYPES:
            return ""
        raise TaskDataError(f"{label}不能为空")

    if data_type in BINARY_TYPES:
        raise TaskDataError(f"{label}是二进制字段，不支持在页面修改")

    if data_type in INTEGER_TYPES:
        if isinstance(value, bool):
            return int(value)
        try:
            return int(str(value).strip())
        except (TypeError, ValueError) as exc:
            raise TaskDataError(f"{label}应为整数") from exc

    if data_type in DECIMAL_TYPES:
        try:
            return Decimal(str(value).strip())
        except (InvalidOperation, ValueError) as exc:
            raise TaskDataError(f"{label}应为数字") from exc

    if data_type in FLOAT_TYPES:
        try:
            return float(value)
        except (TypeError, ValueError) as exc:
            raise TaskDataError(f"{label}应为数字") from exc

    if data_type in DATE_TYPES:
        text = str(value).strip()[:10]
        try:
            return datetime.strptime(text, "%Y-%m-%d").date().isoformat()
        except ValueError as exc:
            raise TaskDataError(f"{label}格式应为 YYYY-MM-DD") from exc

    if data_type in DATETIME_TYPES:
        text = str(value).strip().replace("Z", "").replace("T", " ")
        if len(text) == 10:
            text += " 00:00:00"
        try:
            parsed = datetime.strptime(text[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError as exc:
            raise TaskDataError(f"{label}格式应为 YYYY-MM-DD HH:mm:ss") from exc
        return parsed.strftime("%Y-%m-%d %H:%M:%S")

    if data_type == "time":
        text = str(value).strip()[:8]
        try:
            return datetime.strptime(text, "%H:%M:%S").time().isoformat()
        except ValueError as exc:
            raise TaskDataError(f"{label}格式应为 HH:mm:ss") from exc

    text = str(value)
    if data_type in {"enum", "set"}:
        column_type = str(meta.get("column_type") or "")
        match = re.match(r"^(?:enum|set)\((.*)\)$", column_type, re.IGNORECASE)
        if match:
            allowed = [
                item.strip().strip("'").replace("''", "'")
                for item in match.group(1).split(",")
            ]
            if data_type == "enum" and text not in allowed:
                raise TaskDataError(f"{label}只能是：{', '.join(allowed)}")
    elif data_type == "json":
        if isinstance(value, (dict, list)):
            text = json.dumps(value, ensure_ascii=False)
        else:
            text = str(value)
    if max_length is not None and len(text) > max_length:
        raise TaskDataError(f"{label}不能超过 {max_length} 个字符")
    return text


def _source_column_metadata(source: FlowTaskSource) -> dict[str, dict[str, Any]]:
    try:
        rows = taskdb.list_columns(source.database_name, source.table_name)
    except TaskDBError:
        raise
    return {str(item["name"]): item for item in rows}


def _select_columns_for_write(
    source: FlowTaskSource,
    columns: list[dict[str, Any]],
    meta_map: dict[str, dict[str, Any]],
) -> list[str]:
    if source.key_column not in meta_map:
        raise TaskDataError("主键字段不存在，请联系管理员检查配置", code="task_source_invalid", status_code=409)
    values = [source.key_column]
    for item in columns:
        name = str(item.get("column") or "")
        if name and name in meta_map:
            values.append(name)
    return list(dict.fromkeys(values))


def update_task_row(
    source: FlowTaskSource,
    columns: list[dict[str, Any]],
    key: str,
    fields: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    key_value = _validated_key(key)
    if not isinstance(fields, dict) or not fields:
        raise TaskDataError("请填写需要修改的字段")
    editable = {
        str(item["column"]): item
        for item in columns
        if item.get("editable") and item.get("column") != source.key_column
    }
    if not editable:
        raise TaskDataError(
            "该流程未配置可修改字段，请联系管理员",
            code="field_not_editable",
            status_code=403,
        )
    unknown = [name for name in fields if name not in editable]
    if unknown:
        raise TaskDataError(
            f"字段不允许修改：{unknown[0]}",
            code="field_not_editable",
            status_code=403,
        )

    meta_map = _source_column_metadata(source)
    missing = [name for name in fields if name not in meta_map]
    if missing:
        raise TaskDataError(
            f"字段不存在：{missing[0]}，请联系管理员检查配置",
            code="task_source_invalid",
            status_code=409,
        )
    values = {
        name: _coerce_value(
            meta_map[name],
            value,
            str(editable[name].get("alias") or name),
        )
        for name, value in fields.items()
    }
    select_columns = _select_columns_for_write(source, columns, meta_map)

    try:
        before, after = taskdb.update_row(
            source.database_name,
            source.table_name,
            source.key_column,
            key_value,
            values,
            select_columns,
        )
    except TaskDBDuplicateKey as exc:
        raise TaskDataError(
            "该主键对应多条记录，无法修改",
            code="task_key_not_unique",
            status_code=409,
        ) from exc
    if before is None:
        raise TaskDataError("记录不存在", code="task_data_not_found", status_code=404)

    before_data = taskdb.serialize_row(before)
    after_data = taskdb.serialize_row(after or before)
    after_data["__key"] = after_data.get(source.key_column)
    return before_data, after_data


def delete_task_row(
    source: FlowTaskSource,
    columns: list[dict[str, Any]],
    key: str,
) -> dict[str, Any]:
    key_value = _validated_key(key)
    meta_map = _source_column_metadata(source)
    select_columns = _select_columns_for_write(source, columns, meta_map)
    try:
        before = taskdb.delete_row(
            source.database_name,
            source.table_name,
            source.key_column,
            key_value,
            select_columns,
        )
    except TaskDBDuplicateKey as exc:
        raise TaskDataError(
            "该主键对应多条记录，无法删除",
            code="task_key_not_unique",
            status_code=409,
        ) from exc
    if before is None:
        raise TaskDataError("记录不存在", code="task_data_not_found", status_code=404)
    return taskdb.serialize_row(before)
