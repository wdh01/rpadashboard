from __future__ import annotations

import httpx

BASE = "http://127.0.0.1:8080"


def login(client: httpx.Client, username: str, password: str) -> bool:
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    print("login", username, response.status_code)
    if response.status_code == 200:
        client.headers["X-CSRF-Token"] = client.cookies.get("rpa_csrf") or ""
        return True
    return False


def main() -> int:
    admin = httpx.Client(base_url=BASE, trust_env=False, timeout=30)
    if not login(admin, "admin", "Admin@12345"):
        return 1

    departments = admin.get("/api/admin/departments").json()["departments"]
    dept2 = next((item for item in departments if item["name"] == "隔离测试部门"), None)
    if dept2 is None:
        response = admin.post("/api/admin/departments", json={"name": "隔离测试部门"})
        print("create dept", response.status_code, response.text[:200])
        dept2 = response.json()["department"]
    dept2_id = dept2["id"]

    users = admin.get("/api/admin/users").json()["users"]
    user2 = next((item for item in users if item["username"] == "testdept2"), None)
    if user2 is None:
        response = admin.post(
            "/api/admin/users",
            json={
                "username": "testdept2",
                "password": "Test@12345",
                "display_name": "隔离测试账号",
                "department_id": dept2_id,
                "flow_ids": [],
            },
        )
        print("create user", response.status_code, response.text[:200])
        user2 = response.json()["user"]
    user2_id = user2["id"]

    executors = admin.get(f"/api/admin/executors?department_id={dept2_id}").json()["executors"]
    if not executors:
        response = admin.post(
            "/api/admin/executors",
            json={"department_id": dept2_id, "name": "李四", "sort_order": 1},
        )
        print("create executor", response.status_code, response.text[:200])

    # 确保账号没有流程权限
    admin.put(f"/api/admin/users/{user2_id}/flows", json={"flow_ids": []})

    other = httpx.Client(base_url=BASE, trust_env=False, timeout=30)
    if not login(other, "testdept2", "Test@123456"):
        if not login(other, "testdept2", "Test@12345"):
            return 1
        change = other.post(
            "/api/auth/change-password",
            json={"old_password": "Test@12345", "new_password": "Test@123456"},
        )
        print("change password", change.status_code, change.text[:200])

    admin_flows = admin.get("/api/admin/flows").json()["flows"]
    if not admin_flows:
        print("no flows; run smoke_api.py first")
        return 1
    flow_id = admin_flows[0]["id"]

    flows = other.get("/api/flows")
    print("isolated flows", flows.status_code, flows.text[:300])
    doc = other.get(f"/api/flows/{flow_id}/doc")
    print("isolated doc", doc.status_code, doc.text[:200])
    run = other.post(
        f"/api/flows/{flow_id}/run",
        json={"executor_id": 1, "client_token": "a" * 16},
    )
    print("isolated run", run.status_code, run.text[:200])
    executors = other.get("/api/executors")
    print("isolated executors", executors.status_code, executors.text[:300])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
