from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any

MAX_PARAMS = 30
MAX_TAGS = 20
NAME_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
TAG_PATTERN = re.compile(r"^[^\s,]{1,50}$")

PARAM_TYPES = ("text", "textarea", "select", "number", "boolean", "date")
PARAM_SOURCES = ("input", "executor_user_id", "executor_name", "operator", "fixed")


class ParamError(Exception):
    def __init__(self, message: str, *, code: str = "param_invalid", field: str | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.field = field


def _text(value: Any, limit: int) -> str:
    if value is None:
        return ""
    return str(value)[:limit]


def _option_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return "" if value is None else str(value)


def normalize_defs(items: Any) -> list[dict[str, Any]]:
    """校验并规范化管理端提交的参数定义。"""
    if items is None:
        return []
    if not isinstance(items, list):
        raise ParamError("参数配置格式不正确")
    if len(items) > MAX_PARAMS:
        raise ParamError(f"参数数量不能超过 {MAX_PARAMS} 个")

    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw in enumerate(items):
        if not isinstance(raw, dict):
            raise ParamError("参数配置格式不正确")
        name = _text(raw.get("name"), 64).strip()
        if not NAME_PATTERN.match(name):
            raise ParamError(
                f"第 {index + 1} 个参数名不合法，只能使用字母、数字和下划线，且不能以数字开头",
                field="name",
            )
        if name in seen:
            raise ParamError(f"参数名「{name}」重复")
        seen.add(name)

        type_ = _text(raw.get("type") or "text", 20).strip() or "text"
        if type_ not in PARAM_TYPES:
            raise ParamError(f"参数「{name}」的类型不支持")
        source = _text(raw.get("source") or "input", 30).strip() or "input"
        if source not in PARAM_SOURCES:
            raise ParamError(f"参数「{name}」的取值来源不支持")

        label = _text(raw.get("label"), 100).strip() or name
        options: list[dict[str, str]] = []
        seen_options: set[str] = set()
        raw_options = raw.get("options")
        if raw_options is not None:
            if not isinstance(raw_options, list) or len(raw_options) > 100:
                raise ParamError(f"参数「{label}」的选项配置不正确")
            for option in raw_options:
                if not isinstance(option, dict):
                    raise ParamError(f"参数「{label}」的选项配置不正确")
                value = _option_value(option.get("value"))
                option_label = _text(option.get("label"), 100).strip() or value
                if not value:
                    raise ParamError(f"参数「{label}」的选项值不能为空")
                if value in seen_options:
                    raise ParamError(f"参数「{label}」的选项值「{value}」重复")
                seen_options.add(value)
                options.append({"value": value, "label": option_label})

        if type_ == "select" and not options:
            raise ParamError(f"参数「{label}」是下拉选择，至少要配置一个选项")

        if type_ == "select" and not _is_blank(raw.get("default")):
            if _option_value(raw.get("default")) not in {item["value"] for item in options}:
                raise ParamError(f"参数「{label}」的默认值不在下拉选项中")

        if source == "fixed" and bool(raw.get("required")) and _is_blank(raw.get("default")):
            raise ParamError(f"固定参数「{label}」必须填写固定值")

        max_length = raw.get("max_length")
        try:
            max_length = int(max_length) if max_length not in (None, "") else None
        except (TypeError, ValueError) as exc:
            raise ParamError(f"参数「{label}」的最大长度不正确") from exc
        if max_length is not None:
            max_length = max(1, min(max_length, 2000))

        min_value = _optional_float(raw.get("min"), label, "最小值")
        max_value = _optional_float(raw.get("max"), label, "最大值")

        order = raw.get("order")
        try:
            order = int(order) if order not in (None, "") else index
        except (TypeError, ValueError):
            order = index

        hidden = bool(raw.get("hidden"))
        if source != "fixed":
            hidden = False

        result.append(
            {
                "name": name,
                "label": label,
                "type": type_,
                "source": source,
                "required": bool(raw.get("required")),
                "default": raw.get("default"),
                "placeholder": _text(raw.get("placeholder"), 200),
                "help": _text(raw.get("help"), 500),
                "options": options,
                "max_length": max_length,
                "min": min_value,
                "max": max_value,
                "hidden": hidden,
                "order": order,
            }
        )

    result.sort(key=lambda item: item["order"])
    for index, item in enumerate(result):
        item["order"] = index
    return result


def _optional_float(value: Any, label: str, field: str) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ParamError(f"参数「{label}」的{field}不正确") from exc


def load_defs(raw: str | None) -> list[dict[str, Any]]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    try:
        return normalize_defs(data)
    except ParamError:
        return []


def dump_defs(defs: list[dict[str, Any]]) -> str:
    return json.dumps(defs, ensure_ascii=False)


def load_tags(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    return [str(item) for item in data if str(item).strip()][:MAX_TAGS]


def normalize_tags(tags: Any) -> list[str]:
    if tags is None:
        return []
    if not isinstance(tags, list):
        raise ParamError("标签格式不正确")
    result: list[str] = []
    for item in tags:
        value = _text(item, 50).strip()
        if not value:
            continue
        if not TAG_PATTERN.match(value):
            raise ParamError("标签不能包含空格或逗号，长度不超过 50 个字符")
        if value not in result:
            result.append(value)
    if len(result) > MAX_TAGS:
        raise ParamError(f"标签数量不能超过 {MAX_TAGS} 个")
    return result


def dump_tags(tags: list[str]) -> str:
    return json.dumps(tags, ensure_ascii=False)


def load_parameters(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def visible_defs(defs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [item for item in defs if not (item["source"] == "fixed" and item["hidden"])]


def _coerce_value(defn: dict[str, Any], value: Any) -> Any:
    label = defn["label"]
    type_ = defn["type"]

    if type_ in ("text", "textarea"):
        text = "" if value is None else str(value)
        text = text.strip()
        if defn["max_length"] is not None and len(text) > defn["max_length"]:
            raise ParamError(
                f"「{label}」不能超过 {defn['max_length']} 个字符",
                code="param_invalid",
                field=defn["name"],
            )
        return text

    if type_ == "select":
        text = _option_value(value).strip()
        allowed = {option["value"] for option in defn["options"]}
        if text not in allowed:
            raise ParamError(
                f"「{label}」的值不在可选项中",
                code="param_invalid",
                field=defn["name"],
            )
        return text

    if type_ == "number":
        if isinstance(value, bool):
            raise ParamError(f"「{label}」需要填写数字", code="param_invalid", field=defn["name"])
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ParamError(
                f"「{label}」需要填写数字", code="param_invalid", field=defn["name"]
            ) from exc
        if defn["min"] is not None and number < defn["min"]:
            raise ParamError(
                f"「{label}」不能小于 {_format_number(defn['min'])}",
                code="param_invalid",
                field=defn["name"],
            )
        if defn["max"] is not None and number > defn["max"]:
            raise ParamError(
                f"「{label}」不能大于 {_format_number(defn['max'])}",
                code="param_invalid",
                field=defn["name"],
            )
        return int(number) if number.is_integer() else number

    if type_ == "boolean":
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in {"true", "1", "yes", "y", "是"}:
            return True
        if text in {"false", "0", "no", "n", "否", ""}:
            return False
        raise ParamError(f"「{label}」只能选择是或否", code="param_invalid", field=defn["name"])

    if type_ == "date":
        text = "" if value is None else str(value).strip()
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError as exc:
            raise ParamError(
                f"「{label}」的日期格式应为 YYYY-MM-DD",
                code="param_invalid",
                field=defn["name"],
            ) from exc
        return text

    return value


def _format_number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def resolve_parameters(
    defs: list[dict[str, Any]],
    *,
    executor: Any,
    user: Any,
    submitted: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """把参数定义解析成最终传给 Prefect 的 parameters。

    系统参数和固定参数只认服务端数据，前端同名传值会被忽略。
    """
    submitted = submitted or {}
    if not isinstance(submitted, dict):
        raise ParamError("参数格式不正确")
    if len(submitted) > MAX_PARAMS * 2:
        raise ParamError("提交的参数过多")

    result: dict[str, Any] = {}
    for defn in sorted(defs, key=lambda item: item["order"]):
        name = defn["name"]
        label = defn["label"]
        source = defn["source"]

        if source == "executor_user_id":
            value = (getattr(executor, "business_user_id", "") or "").strip()
            if not value:
                raise ParamError(
                    f"执行者「{getattr(executor, 'name', '')}」还没有配置用户ID，"
                    "请联系管理员添加后再运行",
                    code="executor_param_missing",
                    field=name,
                )
            result[name] = value
            continue

        if source == "executor_name":
            result[name] = getattr(executor, "name", "")
            continue

        if source == "operator":
            result[name] = getattr(user, "display_name", "") or getattr(user, "username", "")
            continue

        raw_value = submitted.get(name) if source == "input" else defn.get("default")
        if _is_blank(raw_value):
            if source == "fixed":
                raw_value = defn.get("default")
            if _is_blank(raw_value):
                if defn["required"]:
                    raise ParamError(
                        f"请填写「{label}」" if source == "input" else f"参数「{label}」没有配置值",
                        code="param_required",
                        field=name,
                    )
                continue

        result[name] = _coerce_value(defn, raw_value)

    return result


def schema_properties(schema: Any) -> dict[str, Any]:
    if not isinstance(schema, dict):
        return {}
    properties = schema.get("properties")
    return properties if isinstance(properties, dict) else {}


def missing_declared(parameters: dict[str, Any], schema: Any) -> list[str]:
    """返回流程未声明的参数。

    流程函数没有声明任何参数时，schema.properties 为空；此时 Prefect 会接受
    create_flow_run，但 Worker 执行时会因 unexpected keyword 失败。因此这里
    对空 schema 也拦截，避免提交注定失败的任务。
    """
    if not parameters:
        return []
    properties = schema_properties(schema)
    if not properties:
        return list(parameters.keys())
    return [name for name in parameters if name not in properties]


def _schema_type(prop: Any) -> str | None:
    if not isinstance(prop, dict):
        return None
    type_ = prop.get("type")
    if isinstance(type_, str):
        return type_
    for branch in prop.get("anyOf") or []:
        if isinstance(branch, dict):
            branch_type = branch.get("type")
            if isinstance(branch_type, str) and branch_type != "null":
                return branch_type
    return None


def _schema_enum(prop: Any) -> list[Any] | None:
    if not isinstance(prop, dict):
        return None
    enum = prop.get("enum")
    if isinstance(enum, list):
        return enum
    for branch in prop.get("anyOf") or []:
        if isinstance(branch, dict) and isinstance(branch.get("enum"), list):
            return branch["enum"]
    return None


def coerce_with_schema(parameters: dict[str, Any], schema: Any) -> dict[str, Any]:
    """按部署参数 schema 校正类型，避免数字/布尔以字符串传入。"""
    properties = schema_properties(schema)
    if not properties:
        return parameters

    result = dict(parameters)
    for name, value in parameters.items():
        prop = properties.get(name)
        if prop is None:
            continue
        enum = _schema_enum(prop)
        if enum:
            match = next((item for item in enum if _option_value(item) == _option_value(value)), None)
            if match is None:
                raise ParamError(
                    f"参数「{name}」的值不在允许范围内",
                    code="param_invalid",
                    field=name,
                )
            result[name] = match
            continue

        type_ = _schema_type(prop)
        if type_ in (None, "string"):
            result[name] = _option_value(value)
        elif type_ == "integer":
            try:
                result[name] = int(float(value))
            except (TypeError, ValueError) as exc:
                raise ParamError(
                    f"参数「{name}」需要整数", code="param_invalid", field=name
                ) from exc
        elif type_ == "number":
            try:
                result[name] = float(value)
            except (TypeError, ValueError) as exc:
                raise ParamError(
                    f"参数「{name}」需要数字", code="param_invalid", field=name
                ) from exc
        elif type_ == "boolean":
            if isinstance(value, bool):
                result[name] = value
            else:
                text = _option_value(value).lower()
                if text in {"true", "1", "yes"}:
                    result[name] = True
                elif text in {"false", "0", "no"}:
                    result[name] = False
                else:
                    raise ParamError(
                        f"参数「{name}」需要是或否", code="param_invalid", field=name
                    )
        elif type_ in ("array", "object"):
            if isinstance(value, str):
                try:
                    result[name] = json.loads(value)
                except ValueError as exc:
                    raise ParamError(
                        f"参数「{name}」需要 JSON 格式", code="param_invalid", field=name
                    ) from exc
    return result


def build_form(
    defs: list[dict[str, Any]],
    *,
    executor: Any,
    user: Any,
) -> list[dict[str, Any]]:
    fields: list[dict[str, Any]] = []
    for defn in sorted(defs, key=lambda item: item["order"]):
        if defn["source"] == "fixed" and defn["hidden"]:
            continue
        source = defn["source"]
        if source == "executor_user_id":
            value = (getattr(executor, "business_user_id", "") or "").strip()
        elif source == "executor_name":
            value = getattr(executor, "name", "")
        elif source == "operator":
            value = getattr(user, "display_name", "") or getattr(user, "username", "")
        elif source == "fixed":
            value = defn.get("default")
        else:
            value = defn.get("default")

        fields.append(
            {
                "name": defn["name"],
                "label": defn["label"],
                "type": defn["type"],
                "source": source,
                "required": defn["required"],
                "placeholder": defn["placeholder"],
                "help": defn["help"],
                "options": defn["options"],
                "max_length": defn["max_length"],
                "min": defn["min"],
                "max": defn["max"],
                "value": value,
                "editable": source == "input",
            }
        )
    return fields


def suggest_from_schema(schema: Any) -> list[dict[str, Any]]:
    """把部署的 parameter_openapi_schema 转成可编辑的参数定义。"""
    properties = schema_properties(schema)
    if not properties:
        return []
    required = set(schema.get("required") or []) if isinstance(schema, dict) else set()

    result: list[dict[str, Any]] = []
    for index, (name, prop) in enumerate(properties.items()):
        if not NAME_PATTERN.match(str(name)):
            continue
        prop = prop if isinstance(prop, dict) else {}
        schema_type = _schema_type(prop)
        enum = _schema_enum(prop)
        label = _text(prop.get("title"), 100).strip() or str(name)
        description = _text(prop.get("description"), 500)
        default = prop.get("default")

        if enum:
            type_ = "select"
            options = [
                {"value": _option_value(item), "label": _option_value(item)} for item in enum
            ]
        elif schema_type == "integer" or schema_type == "number":
            type_ = "number"
            options = []
        elif schema_type == "boolean":
            type_ = "boolean"
            options = []
        elif schema_type == "array" or schema_type == "object":
            type_ = "textarea"
            options = []
            description = description or "请填写 JSON 格式的内容"
        elif schema_type == "string" and prop.get("format") == "date":
            type_ = "date"
            options = []
        else:
            type_ = "text"
            options = []

        result.append(
            {
                "name": str(name),
                "label": label,
                "type": type_,
                "source": "input",
                "required": str(name) in required,
                "default": default,
                "placeholder": "",
                "help": description,
                "options": options,
                "max_length": None,
                "min": None,
                "max": None,
                "hidden": False,
                "order": index,
            }
        )
    return result
