from __future__ import annotations

import uuid

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .database import Base
from .utils import utcnow


def new_id() -> str:
    return str(uuid.uuid4())


class Department(Base):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    users = relationship("User", back_populates="department")
    executors = relationship("Executor", back_populates="department")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    display_name = Column(String(100), nullable=False, default="")
    role = Column(String(20), nullable=False, default="dept")  # admin / dept
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    must_change_password = Column(Boolean, nullable=False, default=True)
    last_login_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    department = relationship("Department", back_populates="users")
    permissions = relationship("FlowPermission", back_populates="user", cascade="all, delete-orphan")


class Flow(Base):
    __tablename__ = "flows"

    id = Column(String(36), primary_key=True, default=new_id)
    display_name = Column(String(150), nullable=False)
    deployment_id = Column(String(36), unique=True, nullable=False, index=True)
    deployment_name = Column(String(150), nullable=False, default="")
    prefect_flow_name = Column(String(150), nullable=False, default="")
    work_pool_name = Column(String(150), nullable=False, default="")
    description = Column(Text, nullable=False, default="")
    doc_html = Column(Text, nullable=False, default="")
    param_config = Column(Text, nullable=False, default="[]")
    run_tags = Column(Text, nullable=False, default="[]")
    sort_order = Column(Integer, nullable=False, default=0)
    is_enabled = Column(Boolean, nullable=False, default=True)
    allow_concurrent = Column(Boolean, nullable=False, default=False)
    is_deleted = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    permissions = relationship("FlowPermission", back_populates="flow", cascade="all, delete-orphan")
    attachments = relationship("DocAttachment", back_populates="flow", cascade="all, delete-orphan")
    versions = relationship("DocVersion", back_populates="flow", cascade="all, delete-orphan")
    task_source = relationship(
        "FlowTaskSource",
        back_populates="flow",
        uselist=False,
        cascade="all, delete-orphan",
    )


class FlowPermission(Base):
    __tablename__ = "flow_permissions"
    __table_args__ = (UniqueConstraint("user_id", "flow_id", name="uq_flow_permission"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    flow_id = Column(String(36), ForeignKey("flows.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User", back_populates="permissions")
    flow = relationship("Flow", back_populates="permissions")


class Executor(Base):
    __tablename__ = "executors"

    id = Column(Integer, primary_key=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    business_user_id = Column(String(64), nullable=False, default="")
    is_active = Column(Boolean, nullable=False, default=True)
    sort_order = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    department = relationship("Department", back_populates="executors")


class RunRecord(Base):
    __tablename__ = "run_records"

    id = Column(String(36), primary_key=True, default=new_id)
    flow_id = Column(String(36), ForeignKey("flows.id", ondelete="SET NULL"), nullable=True, index=True)
    deployment_id = Column(String(36), nullable=False, index=True)
    prefect_flow_run_id = Column(String(36), unique=True, nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    executor_id = Column(Integer, ForeignKey("executors.id", ondelete="SET NULL"), nullable=True)
    executor_name = Column(String(100), nullable=False, default="")
    parameters_json = Column(Text, nullable=False, default="{}")
    prefect_run_name = Column(String(200), nullable=False, default="")
    status = Column(String(30), nullable=False, default="SUBMITTED", index=True)
    state_type = Column(String(30), nullable=True)
    state_name = Column(String(60), nullable=True)
    state_message = Column(Text, nullable=True)
    is_external = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)
    submitted_at = Column(DateTime, nullable=True)
    started_at = Column(DateTime, nullable=True)
    ended_at = Column(DateTime, nullable=True)
    cancel_requested_at = Column(DateTime, nullable=True)
    cancel_requested_by = Column(Integer, nullable=True)
    last_synced_at = Column(DateTime, nullable=True)

    flow = relationship("Flow")
    user = relationship("User")
    department = relationship("Department")
    executor = relationship("Executor")


Index("ix_run_records_flow_created", RunRecord.flow_id, RunRecord.created_at)


class FlowTaskSource(Base):
    """流程对应的业务库展示配置（只读）。"""

    __tablename__ = "flow_task_sources"

    id = Column(Integer, primary_key=True)
    flow_id = Column(
        String(36),
        ForeignKey("flows.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    display_name = Column(String(100), nullable=False, default="")
    database_name = Column(String(128), nullable=False)
    table_name = Column(String(128), nullable=False)
    key_column = Column(String(128), nullable=False)
    default_order_column = Column(String(128), nullable=True)
    default_order_direction = Column(String(4), nullable=False, default="desc")
    columns_json = Column(Text, nullable=False, default="[]")
    page_size = Column(Integer, nullable=False, default=20)
    is_enabled = Column(Boolean, nullable=False, default=True)
    created_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    flow = relationship("Flow", back_populates="task_source")


class DocImage(Base):
    __tablename__ = "doc_images"

    id = Column(Integer, primary_key=True)
    flow_id = Column(String(36), ForeignKey("flows.id", ondelete="CASCADE"), nullable=False, index=True)
    stored_name = Column(String(120), unique=True, nullable=False)
    original_name = Column(String(255), nullable=False, default="")
    mime = Column(String(100), nullable=False, default="")
    size = Column(Integer, nullable=False, default=0)
    uploaded_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class DocAttachment(Base):
    __tablename__ = "doc_attachments"

    id = Column(Integer, primary_key=True)
    flow_id = Column(String(36), ForeignKey("flows.id", ondelete="CASCADE"), nullable=False, index=True)
    stored_name = Column(String(120), unique=True, nullable=False)
    original_name = Column(String(255), nullable=False)
    mime = Column(String(120), nullable=False, default="application/octet-stream")
    size = Column(Integer, nullable=False, default=0)
    uploaded_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    flow = relationship("Flow", back_populates="attachments")


class DocVersion(Base):
    __tablename__ = "doc_versions"

    id = Column(Integer, primary_key=True)
    flow_id = Column(String(36), ForeignKey("flows.id", ondelete="CASCADE"), nullable=False, index=True)
    version = Column(Integer, nullable=False, default=1)
    doc_html = Column(Text, nullable=False, default="")
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    flow = relationship("Flow", back_populates="versions")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=True)
    username = Column(String(64), nullable=False, default="")
    action = Column(String(80), nullable=False, index=True)
    target_type = Column(String(50), nullable=True)
    target_id = Column(String(100), nullable=True)
    detail = Column(Text, nullable=True)
    ip = Column(String(64), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)


class SessionRecord(Base):
    __tablename__ = "sessions"

    id = Column(String(64), primary_key=True)  # sha256(token)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False, index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    ip = Column(String(64), nullable=True)
    user_agent = Column(String(300), nullable=True)


class Setting(Base):
    __tablename__ = "settings"

    key = Column(String(80), primary_key=True)
    value = Column(Text, nullable=False, default="")
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)
