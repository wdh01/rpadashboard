from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = BASE_DIR / "backend"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "RPA 流程中心"
    app_version: str = "1.0.0"
    secret_key: str = "please-change-me-in-env"

    host: str = "0.0.0.0"
    port: int = 8080

    data_dir: Path = BASE_DIR / "data"
    upload_dir: Path = BASE_DIR / "data" / "uploads"
    log_dir: Path = BASE_DIR / "logs"
    database_url: str = ""
    frontend_dist: Path = BASE_DIR / "frontend" / "dist"

    prefect_api_url: str = "http://127.0.0.1:4200/api"
    prefect_api_key: str = ""
    prefect_ui_url: str = "http://127.0.0.1:4200"
    prefect_work_pool: str = "autoconsole"
    prefect_timeout_seconds: float = 20.0

    session_ttl_hours: int = 12
    cookie_secure: bool = False
    admin_username: str = "admin"
    admin_password: str = "admin123456"
    run_retention_days: int = 180

    login_max_attempts: int = 5
    login_lock_minutes: int = 5

    max_image_mb: int = 5
    max_attachment_mb: int = 20

    # 执行数据 MySQL（业务库），查看为只读，修改/删除受后台配置和审计控制
    task_db_host: str = ""
    task_db_port: int = 3306
    task_db_user: str = ""
    task_db_password: str = ""
    task_db_charset: str = "utf8mb4"
    task_db_connect_timeout: int = 5
    task_db_read_timeout: int = 10
    task_db_query_timeout_ms: int = 5000

    @property
    def task_db_configured(self) -> bool:
        return bool(self.task_db_host and self.task_db_user)

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{(self.data_dir / 'portal.db').as_posix()}"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "backups").mkdir(parents=True, exist_ok=True)


settings = Settings()
