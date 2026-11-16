from __future__ import annotations

import sys

import httpx

BASE = "http://127.0.0.1:8080"
ADMIN_PASSWORD = "Admin@12345"
INITIAL_ADMIN_PASSWORD = "admin123456"


def show(label: str, response: httpx.Response) -> dict | list | str:
    print(f"\n=== {label} [{response.status_code}] ===")
    if response.status_code >= 400:
        print(response.text[:2000])
        return {}
    data = response.json()
    text = str(data)
    print(text[:2000] + ("..." if len(text) > 2000 else ""))
    return data


def main() -> int:
    client = httpx.Client(base_url=BASE, trust_env=False, timeout=30)
    response = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": INITIAL_ADMIN_PASSWORD},
    )
    if response.status_code == 401:
        response = client.post(
            "/api/auth/login",
            json={"username": "admin", "password": ADMIN_PASSWORD},
        )
    data = show("login admin", response)
    if response.status_code != 200:
        return 1

    csrf = client.cookies.get("rpa_csrf")
    client.headers["X-CSRF-Token"] = csrf or ""

    if data.get("user", {}).get("must_change_password"):
        show(
            "change admin password",
            client.post(
                "/api/auth/change-password",
                json={
                    "old_password": INITIAL_ADMIN_PASSWORD,
                    "new_password": ADMIN_PASSWORD,
                },
            ),
        )

    show("me", client.get("/api/auth/me"))
    deployments = show("admin deployments", client.get("/api/admin/deployments"))
    flows = show("admin flows", client.get("/api/admin/flows"))

    deployment_id = None
    if isinstance(deployments, dict):
        for item in deployments.get("deployments", []):
            if item.get("name") == "test_failed_msg":
                deployment_id = item.get("id")
                break

    existing_flow_id = None
    if isinstance(flows, dict):
        for item in flows.get("flows", []):
            if item.get("deployment_id") == deployment_id:
                existing_flow_id = item.get("id")
                break

    if existing_flow_id is None and deployment_id:
        created = show(
            "create test flow",
            client.post(
                "/api/admin/flows",
                json={
                    "deployment_id": deployment_id,
                    "display_name": "测试流程（验收用）",
                    "description": "用于验收运行与停止，不是生产流程",
                    "sort_order": 999,
                    "is_enabled": True,
                    "allow_concurrent": False,
                },
            ),
        )
        existing_flow_id = created.get("flow", {}).get("id")

    departments = show("admin departments", client.get("/api/admin/departments"))
    department_id = None
    if isinstance(departments, dict):
        for item in departments.get("departments", []):
            if item.get("name") == "测试部门":
                department_id = item.get("id")
                break
    if department_id is None:
        created = show(
            "create department",
            client.post("/api/admin/departments", json={"name": "测试部门"}),
        )
        department_id = created.get("department", {}).get("id")

    executors = show("admin executors", client.get("/api/admin/executors"))
    executor_id = None
    if isinstance(executors, dict):
        for item in executors.get("executors", []):
            if item.get("name") == "张三" and item.get("department_id") == department_id:
                executor_id = item.get("id")
                break
    if executor_id is None:
        created = show(
            "create executor",
            client.post(
                "/api/admin/executors",
                json={"department_id": department_id, "name": "张三", "sort_order": 1},
            ),
        )
        executor_id = created.get("executor", {}).get("id")

    users = show("admin users", client.get("/api/admin/users"))
    user_id = None
    if isinstance(users, dict):
        for item in users.get("users", []):
            if item.get("username") == "testdept":
                user_id = item.get("id")
                break
    if user_id is None:
        created = show(
            "create department account",
            client.post(
                "/api/admin/users",
                json={
                    "username": "testdept",
                    "password": "Test@12345",
                    "display_name": "测试部门账号",
                    "department_id": department_id,
                    "flow_ids": [existing_flow_id] if existing_flow_id else [],
                },
            ),
        )
        user_id = created.get("user", {}).get("id")

    show("admin flows after create", client.get("/api/admin/flows"))

    if user_id and existing_flow_id:
        show(
            "set account flows",
            client.put(
                f"/api/admin/users/{user_id}/flows",
                json={"flow_ids": [existing_flow_id]},
            ),
        )
        show(
            "set flow permissions",
            client.put(
                f"/api/admin/flows/{existing_flow_id}/permissions",
                json={"user_ids": [user_id]},
            ),
        )

    show(
        "save doc",
        client.put(
            f"/api/admin/flows/{existing_flow_id}/doc",
            json={
                "doc_html": (
                    "<h2>测试流程使用说明</h2>"
                    "<p>这是<strong>验收用</strong>流程说明。</p>"
                    "<ol><li>选择执行者</li><li>点击运行</li><li>观察状态</li></ol>"
                )
            },
        ),
    )

    # ---------------------------------------------------------- dept account
    dept = httpx.Client(base_url=BASE, trust_env=False, timeout=30)
    response = dept.post(
        "/api/auth/login",
        json={"username": "testdept", "password": "Test@123456"},
    )
    if response.status_code == 401:
        response = dept.post(
            "/api/auth/login",
            json={"username": "testdept", "password": "Test@12345"},
        )
    show("login dept", response)
    dept.headers["X-CSRF-Token"] = dept.cookies.get("rpa_csrf") or ""
    if response.status_code == 200 and response.json().get("user", {}).get("must_change_password"):
        show(
            "change dept password",
            dept.post(
                "/api/auth/change-password",
                json={"old_password": "Test@12345", "new_password": "Test@123456"},
            ),
        )
    show("dept flows", dept.get("/api/flows"))
    show("dept executors", dept.get("/api/executors"))
    show("dept doc", dept.get(f"/api/flows/{existing_flow_id}/doc"))
    show("dept current", dept.get(f"/api/flows/{existing_flow_id}/current"))

    return 0


if __name__ == "__main__":
    sys.exit(main())
