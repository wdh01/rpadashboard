from __future__ import annotations

import asyncio
import logging
import secrets
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .database import Base, SessionLocal, engine
from .deps import CSRF_COOKIE
from .migrations import ensure_schema
from .models import User
from .prefect_client import PrefectError
from .routers import (
    admin_flows,
    admin_org,
    admin_runs,
    admin_settings,
    admin_task_data,
    auth,
    flows,
    public,
    task_data,
)
from .security import hash_password
from .services import settings as settings_service
from .services.runs import cleanup_old_runs
from .utils import utcnow

logger = logging.getLogger("rpa_portal")


def configure_logging() -> None:
    settings.ensure_dirs()
    root = logging.getLogger()
    if root.handlers:
        return
    root.setLevel(logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    root.addHandler(console)

    file_handler = RotatingFileHandler(
        settings.log_dir / "app.log",
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    # Prefect 轮询较频繁，避免把每次 HTTP 请求都写进日志
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def seed_admin() -> None:
    with SessionLocal() as db:
        admin = db.query(User).filter(User.role == "admin").first()
        if admin is None:
            admin = User(
                username=settings.admin_username,
                password_hash=hash_password(settings.admin_password),
                display_name="系统管理员",
                role="admin",
                is_active=True,
                must_change_password=True,
            )
            db.add(admin)
            db.commit()
            logger.warning(
                "已创建初始管理员账号 %s，请首次登录后立即修改密码",
                settings.admin_username,
            )
        settings_service.ensure_defaults(db)


async def retention_loop() -> None:
    while True:
        await asyncio.sleep(24 * 3600)
        try:
            with SessionLocal() as db:
                runtime = settings_service.runtime_settings(db)
                deleted = cleanup_old_runs(db, runtime["run_retention_days"])
                if deleted:
                    logger.info("已清理 %s 条过期运行记录", deleted)
        except Exception:  # noqa: BLE001
            logger.exception("清理过期运行记录失败")


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: ARG001
    configure_logging()
    settings.ensure_dirs()
    Base.metadata.create_all(bind=engine)
    ensure_schema(engine)
    seed_admin()
    task = asyncio.create_task(retention_loop())
    logger.info("RPA 流程中心已启动，Prefect: %s", settings.prefect_api_url)
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def csrf_middleware(request: Request, call_next):
    if (
        request.method in {"POST", "PUT", "PATCH", "DELETE"}
        and request.url.path.startswith("/api/")
        and request.url.path != "/api/auth/login"
    ):
        cookie = request.cookies.get(CSRF_COOKIE)
        header = request.headers.get("x-csrf-token")
        if not cookie or not header or not secrets.compare_digest(cookie, header):
            return JSONResponse(
                status_code=403,
                content={"detail": "CSRF 校验失败，请刷新页面后重试"},
            )
    return await call_next(request)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


@app.exception_handler(PrefectError)
async def prefect_error_handler(request: Request, exc: PrefectError):  # noqa: ARG001
    return JSONResponse(
        status_code=503,
        content={
            "detail": {
                "code": "prefect_error",
                "message": exc.message,
                "detail": exc.detail,
            }
        },
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    logger.exception("未处理异常 %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "服务器内部错误，请联系管理员"})


app.include_router(public.router)
app.include_router(auth.router)
app.include_router(flows.router)
app.include_router(admin_org.router)
app.include_router(admin_flows.router)
app.include_router(admin_runs.router)
app.include_router(admin_settings.router)
app.include_router(admin_task_data.router)
app.include_router(task_data.router)


DIST_DIR = settings.frontend_dist
if (DIST_DIR / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="assets")


@app.get("/{full_path:path}", include_in_schema=False)
async def spa_fallback(full_path: str):
    if full_path.startswith("api/"):
        return JSONResponse(status_code=404, content={"detail": "接口不存在"})

    dist = DIST_DIR.resolve()
    if dist.is_dir():
        candidate = (dist / full_path).resolve()
        if candidate.is_file() and candidate.is_relative_to(dist):
            return FileResponse(candidate)
        index = dist / "index.html"
        if index.is_file():
            return FileResponse(index)

    if full_path in {"", "index.html"}:
        return JSONResponse(
            status_code=200,
            content={
                "message": "前端尚未构建。开发模式请访问 http://127.0.0.1:5173，或执行 frontend 目录下的 npm run build。"
            },
        )
    return JSONResponse(status_code=404, content={"detail": "页面不存在"})


if __name__ == "__main__":
    uvicorn.run(app, host=settings.host, port=settings.port, log_config=None)
