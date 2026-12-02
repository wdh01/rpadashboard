from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class RunRequest(BaseModel):
    executor_id: int
    client_token: str = Field(min_length=8, max_length=80)
    parameters: dict[str, Any] = Field(default_factory=dict)

    @field_validator("parameters")
    @classmethod
    def check_parameters(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(value) > 60:
            raise ValueError("提交的参数过多")
        for key, item in value.items():
            if not isinstance(key, str) or len(key) > 64:
                raise ValueError("参数名不合法")
            if item is None or isinstance(item, (str, int, float, bool)):
                if isinstance(item, str) and len(item) > 4000:
                    raise ValueError(f"参数「{key}」内容过长")
                continue
            raise ValueError(f"参数「{key}」的值类型不支持")
        return value


class CancelRequest(BaseModel):
    prefect_flow_run_id: str | None = None


class DepartmentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    is_active: bool | None = None


class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=100)
    department_id: int
    flow_ids: list[str] = Field(default_factory=list)


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    department_id: int | None = None
    is_active: bool | None = None


class ResetPasswordRequest(BaseModel):
    password: str = Field(min_length=8, max_length=128)


class FlowCreate(BaseModel):
    deployment_id: str = Field(min_length=1, max_length=64)
    display_name: str = Field(min_length=1, max_length=150)
    description: str = Field(default="", max_length=2000)
    sort_order: int = 0
    is_enabled: bool = True
    allow_concurrent: bool = False


class FlowUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    sort_order: int | None = None
    is_enabled: bool | None = None
    allow_concurrent: bool | None = None


class VisibilityUpdate(BaseModel):
    user_ids: list[int] = Field(default_factory=list)


class UserFlowsUpdate(BaseModel):
    flow_ids: list[str] = Field(default_factory=list)


class DocUpdate(BaseModel):
    doc_html: str = Field(default="", max_length=2_000_000)


class ExecutorCreate(BaseModel):
    department_id: int
    name: str = Field(min_length=1, max_length=100)
    business_user_id: str = Field(default="", max_length=64)
    sort_order: int = 0


class ExecutorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    department_id: int | None = None
    business_user_id: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None
    sort_order: int | None = None


class FlowParamOption(BaseModel):
    value: str = Field(min_length=1, max_length=500)
    label: str = Field(min_length=1, max_length=100)


class FlowParamDef(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    label: str = Field(default="", max_length=100)
    type: Literal["text", "textarea", "select", "number", "boolean", "date"] = "text"
    source: Literal[
        "input", "executor_user_id", "executor_name", "operator", "fixed"
    ] = "input"
    required: bool = False
    default: Any = None
    placeholder: str = Field(default="", max_length=200)
    help: str = Field(default="", max_length=500)
    options: list[FlowParamOption] = Field(default_factory=list, max_length=100)
    max_length: int | None = Field(default=None, ge=1, le=2000)
    min: float | None = None
    max: float | None = None
    hidden: bool = False
    order: int = 0


class FlowParamsSave(BaseModel):
    defs: list[FlowParamDef] = Field(default_factory=list, max_length=30)
    tags: list[str] = Field(default_factory=list, max_length=20)


class TaskSourceColumn(BaseModel):
    column: str = Field(min_length=1, max_length=128)
    alias: str = Field(min_length=1, max_length=100)
    visible_list: bool = True
    visible_detail: bool = True
    order: int = 0
    width: int | None = Field(default=None, ge=40, le=800)
    align: str = Field(default="left", max_length=10)
    type: str = Field(default="text", max_length=20)
    value_map: dict[str, dict[str, str]] = Field(default_factory=dict)
    empty_text: str = Field(default="—", max_length=50)
    searchable: bool = False
    filterable: bool = False
    filter_type: str | None = Field(default=None, max_length=20)
    sortable: bool = False
    editable: bool = False


class TaskSourceSave(BaseModel):
    display_name: str = Field(default="", max_length=100)
    database_name: str = Field(min_length=1, max_length=128)
    table_name: str = Field(min_length=1, max_length=128)
    key_column: str = Field(min_length=1, max_length=128)
    default_order_column: str | None = Field(default=None, max_length=128)
    default_order_direction: str = Field(default="desc", max_length=4)
    columns: list[TaskSourceColumn] = Field(min_length=1, max_length=50)
    page_size: int = Field(default=20, ge=1, le=100)
    is_enabled: bool = True


class TaskSourcePreview(TaskSourceSave):
    limit: int = Field(default=5, ge=1, le=20)


class TaskDataUpdateRequest(BaseModel):
    key: str = Field(min_length=1, max_length=255)
    fields: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(default="", max_length=200)


class TaskDataDeleteRequest(BaseModel):
    key: str = Field(min_length=1, max_length=255)
    reason: str = Field(default="", max_length=200)


class SettingsUpdate(BaseModel):
    portal_name: str = Field(min_length=1, max_length=100)
    announcement: str = Field(default="", max_length=5000)
    run_retention_days: int = Field(default=180, ge=1, le=3650)
    allow_cancel_external: bool = True

    @field_validator("portal_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        return value.strip()
