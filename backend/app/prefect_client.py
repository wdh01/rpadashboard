from __future__ import annotations

import threading
import time
from typing import Any
from urllib.parse import quote

import httpx

from .config import settings
from .utils import parse_iso, utcnow

ACTIVE_STATE_TYPES = ["PENDING", "SCHEDULED", "RUNNING", "CANCELLING"]
TERMINAL_STATE_TYPES = {"COMPLETED", "FAILED", "CANCELLED", "CRASHED"}


class PrefectError(Exception):
    def __init__(self, message: str, status_code: int | None = None, detail: Any = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.detail = detail


class PrefectClient:
    def __init__(self) -> None:
        raw = settings.prefect_api_url.rstrip("/")
        if not raw.endswith("/api"):
            raw += "/api"
        self.base_url = raw + "/"
        headers = {"Accept": "application/json"}
        if settings.prefect_api_key:
            headers["Authorization"] = f"Bearer {settings.prefect_api_key}"
        self._client = httpx.Client(
            base_url=self.base_url,
            headers=headers,
            timeout=settings.prefect_timeout_seconds,
            trust_env=False,
        )
        self._lock = threading.Lock()
        self._cache: dict[str, tuple[float, Any]] = {}

    # ------------------------------------------------------------------ core
    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            response = self._client.request(method, path.lstrip("/"), **kwargs)
        except httpx.RequestError as exc:
            raise PrefectError(f"无法连接 Prefect 服务：{exc.__class__.__name__}") from exc

        if response.status_code >= 400:
            detail: Any
            try:
                payload = response.json()
                detail = payload.get("detail") if isinstance(payload, dict) else payload
            except Exception:
                detail = response.text[:800]
            raise PrefectError(
                f"Prefect 接口返回 {response.status_code}",
                status_code=response.status_code,
                detail=detail,
            )

        if response.status_code == 204:
            return None
        try:
            return response.json()
        except Exception:
            return response.text

    def _cached(self, key: str, ttl: float, loader):
        now = time.monotonic()
        with self._lock:
            item = self._cache.get(key)
            if item and now - item[0] < ttl:
                return item[1]
        value = loader()
        with self._lock:
            self._cache[key] = (time.monotonic(), value)
        return value

    def invalidate(self, prefix: str | None = None) -> None:
        with self._lock:
            if prefix is None:
                self._cache.clear()
            else:
                for key in list(self._cache):
                    if key.startswith(prefix):
                        self._cache.pop(key, None)

    # ----------------------------------------------------------- deployments
    def _load_deployments(self) -> list[dict[str, Any]]:
        deployments = self._request("POST", "deployments/filter", json={"limit": 200})
        flows = self._request("POST", "flows/filter", json={"limit": 200})
        flow_names = {item["id"]: item.get("name", "") for item in flows}
        result: list[dict[str, Any]] = []
        for item in deployments:
            result.append(
                {
                    "id": item.get("id"),
                    "name": item.get("name", ""),
                    "flow_id": item.get("flow_id"),
                    "flow_name": flow_names.get(item.get("flow_id"), ""),
                    "work_pool_name": item.get("work_pool_name") or "",
                    "work_queue_name": item.get("work_queue_name") or "",
                    "paused": bool(item.get("paused")),
                    "status": item.get("status") or ("PAUSED" if item.get("paused") else "READY"),
                    "tags": item.get("tags") or [],
                    "description": item.get("description") or "",
                    "created": item.get("created"),
                    "updated": item.get("updated"),
                    "parameter_openapi_schema": item.get("parameter_openapi_schema") or {},
                }
            )
        result.sort(key=lambda row: (row.get("flow_name") or "", row.get("name") or ""))
        return result

    def list_deployments(self, force: bool = False) -> list[dict[str, Any]]:
        if force:
            self.invalidate("deployments")
        return self._cached("deployments", 10.0, self._load_deployments)

    def get_deployment(self, deployment_id: str) -> dict[str, Any] | None:
        for item in self.list_deployments():
            if item["id"] == deployment_id:
                return item
        try:
            item = self._request("GET", f"deployments/{quote(deployment_id)}")
        except PrefectError as exc:
            if exc.status_code == 404:
                return None
            raise
        return {
            "id": item.get("id"),
            "name": item.get("name", ""),
            "flow_id": item.get("flow_id"),
            "flow_name": "",
            "work_pool_name": item.get("work_pool_name") or "",
            "work_queue_name": item.get("work_queue_name") or "",
            "paused": bool(item.get("paused")),
            "status": item.get("status") or "",
            "tags": item.get("tags") or [],
            "description": item.get("description") or "",
            "created": item.get("created"),
            "updated": item.get("updated"),
            "parameter_openapi_schema": item.get("parameter_openapi_schema") or {},
        }

    # --------------------------------------------------------------- workers
    def _load_workers(self, pool: str) -> list[dict[str, Any]]:
        return self._request(
            "POST",
            f"work_pools/{quote(pool, safe='')}/workers/filter",
            json={"limit": 100},
        )

    def list_workers(self, pool: str, force: bool = False) -> list[dict[str, Any]]:
        if not pool:
            pool = settings.prefect_work_pool
        if not pool:
            return []
        key = f"workers:{pool}"
        if force:
            self.invalidate("workers:")
        return self._cached(key, 8.0, lambda: self._load_workers(pool))

    def is_worker_online(self, pool: str) -> bool:
        try:
            workers = self.list_workers(pool)
        except PrefectError:
            return False
        for worker in workers:
            if worker.get("status") != "ONLINE":
                continue
            heartbeat = parse_iso(worker.get("last_heartbeat_time"))
            if heartbeat is None:
                return True
            age = (utcnow() - heartbeat).total_seconds()
            if age <= 180:
                return True
        return False

    # -------------------------------------------------------------- flow runs
    def active_runs(self, deployment_ids: list[str], force: bool = False) -> list[dict[str, Any]]:
        ids = [item for item in deployment_ids if item]
        if not ids:
            return []
        key = "active:" + ",".join(sorted(ids))
        if force:
            self.invalidate("active:")
        return self._cached(key, 2.0, lambda: self._load_active_runs(ids))

    def _load_active_runs(self, ids: list[str]) -> list[dict[str, Any]]:
        body = {
            "flow_runs": {
                "deployment_id": {"any_": ids},
                "state": {"type": {"any_": ACTIVE_STATE_TYPES}},
            },
            "limit": 100,
            "sort": "START_TIME_DESC",
        }
        return self._request("POST", "flow_runs/filter", json=body)

    def create_flow_run(
        self,
        deployment_id: str,
        name: str,
        parameters: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "name": name,
            "parameters": parameters or {},
        }
        if idempotency_key:
            body["idempotency_key"] = idempotency_key
        if tags:
            body["tags"] = tags
        result = self._request(
            "POST",
            f"deployments/{quote(deployment_id)}/create_flow_run",
            json=body,
        )
        self.invalidate("active:")
        return result

    def get_flow_run(self, flow_run_id: str) -> dict[str, Any]:
        return self._request("GET", f"flow_runs/{quote(flow_run_id)}")

    def cancel_flow_run(self, flow_run_id: str, message: str = "用户在门户取消") -> Any:
        result = self._request(
            "POST",
            f"flow_runs/{quote(flow_run_id)}/set_state",
            json={
                "state": {
                    "type": "CANCELLED",
                    "name": "Cancelled",
                    "message": message,
                },
                "force": False,
            },
        )
        self.invalidate("active:")
        return result

    # ------------------------------------------------------------------ misc
    def health(self) -> dict[str, Any]:
        try:
            alive = self._request("GET", "health")
            try:
                version = self._request("GET", "admin/version")
            except PrefectError:
                version = self._request("GET", "version")
            return {"ok": bool(alive), "version": version, "url": self.base_url.rstrip("/")}
        except PrefectError as exc:
            return {"ok": False, "error": exc.message, "url": self.base_url.rstrip("/")}

    def flow_run_url(self, flow_run_id: str) -> str | None:
        if not settings.prefect_ui_url:
            return None
        return f"{settings.prefect_ui_url.rstrip('/')}/flow-runs/flow-run/{flow_run_id}"


prefect = PrefectClient()
