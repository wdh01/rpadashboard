from __future__ import annotations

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
    sort_order: int = 0


class ExecutorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    department_id: int | None = None
    is_active: bool | None = None
    sort_order: int | None = None


class SettingsUpdate(BaseModel):
    portal_name: str = Field(min_length=1, max_length=100)
    announcement: str = Field(default="", max_length=5000)
    run_retention_days: int = Field(default=180, ge=1, le=3650)
    allow_cancel_external: bool = True

    @field_validator("portal_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        return value.strip()
