"""运行参数（userId / 业务参数 / 固定参数）接口测试。

需要后端已启动，并用环境变量指定管理员账号：
    BASE_URL=http://127.0.0.1:8080 ADMIN_USERNAME=admin ADMIN_PASSWORD=*** \
        DEPLOYMENT_ID=<prefect deployment id> .venv/Scripts/python.exe backend/tests/param_test.py

测试不会真正提交运行：当前所有部署参数 schema 为空，提交会在参数校验阶段
被拦截，正好用于验证 param_required / executor_param_missing / param_not_declared
三条错误路径。测试会写入部门、执行者、流程和参数配置，生产库请勿直接运行。
"""

from __future__ import annotations

import os
import sys
import uuid

import httpx

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:8080").rstrip("/")
USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123456")
DEPLOYMENT_ID = os.environ.get(
    "DEPLOYMENT_ID", "e21dd252-fda7-4817-937e-f99d2888cdec"
)

FAILURES: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        print(f"PASS  {name}")
    else:
        FAILURES.append(name)
        print(f"FAIL  {name} {detail}")


def _error_code(response: httpx.Response) -> str:
    try:
        detail = response.json().get("detail")
    except ValueError:
        return ""
    return detail.get("code", "") if isinstance(detail, dict) else ""


def main() -> int:
    c = httpx.Client(base_url=BASE, trust_env=False, timeout=30)

    health = c.get("/api/health")
    check("health", health.status_code == 200, health.text[:200])

    login = c.post("/api/auth/login", json={"username": USERNAME, "password": PASSWORD})
    check("login", login.status_code == 200, login.text[:200])
    if login.status_code != 200:
        return 1
    c.headers["X-CSRF-Token"] = c.cookies.get("rpa_csrf") or ""
    if login.json()["user"]["must_change_password"]:
        print("管理员需要先修改初始密码后再运行本测试")
        return 2

    suffix = uuid.uuid4().hex[:6]
    department = c.post(
        "/api/admin/departments", json={"name": f"参数测试部门-{suffix}"}
    )
    check("create department", department.status_code == 200, department.text[:200])
    if department.status_code != 200:
        return 1
    department_id = department.json()["department"]["id"]

    executor = c.post(
        "/api/admin/executors",
        json={
            "department_id": department_id,
            "name": f"参数测试执行者-{suffix}",
            "business_user_id": "1adg6f78",
            "sort_order": 0,
        },
    )
    check("create executor with user id", executor.status_code == 200, executor.text[:300])
    if executor.status_code != 200:
        return 1
    executor_id = executor.json()["executor"]["id"]
    check(
        "executor payload has business_user_id",
        executor.json()["executor"].get("business_user_id") == "1adg6f78",
    )

    created_flow = c.post(
        "/api/admin/flows",
        json={
            "deployment_id": DEPLOYMENT_ID,
            "display_name": f"参数测试流程-{suffix}",
            "description": "",
            "sort_order": 999,
            "is_enabled": True,
            "allow_concurrent": True,
        },
    )
    if created_flow.status_code == 200:
        flow = created_flow.json()["flow"]
    else:
        flows = c.get("/api/admin/flows").json()["flows"]
        matched = [item for item in flows if item["deployment_id"] == DEPLOYMENT_ID]
        if not matched:
            print("无法创建或找到测试流程：", created_flow.text[:300])
            return 1
        flow = matched[0]
    flow_id = flow["id"]

    def param(
        name: str,
        label: str,
        *,
        type_: str = "text",
        source: str = "input",
        required: bool = True,
        default=None,
        options: list[dict] | None = None,
        hidden: bool = False,
        order: int = 0,
    ) -> dict:
        return {
            "name": name,
            "label": label,
            "type": type_,
            "source": source,
            "required": required,
            "default": default,
            "placeholder": "",
            "help": "",
            "options": options or [],
            "max_length": None,
            "min": None,
            "max": None,
            "hidden": hidden,
            "order": order,
        }

    defs = [
        param("userId", "用户ID", source="executor_user_id", order=0),
        param("material_code", "物料编码", order=1),
        param(
            "warehouse",
            "仓库",
            type_="select",
            required=False,
            options=[{"value": "A", "label": "仓库A"}, {"value": "B", "label": "仓库B"}],
            order=2,
        ),
        param(
            "source",
            "来源",
            source="fixed",
            default="portal",
            hidden=True,
            order=3,
        ),
    ]
    saved = c.put(
        f"/api/admin/flows/{flow_id}/parameters",
        json={"defs": defs, "tags": ["feishu_bot"]},
    )
    check("save parameters", saved.status_code == 200, saved.text[:400])
    if saved.status_code != 200:
        return 1
    check("saved defs count", len(saved.json()["defs"]) == 4)
    check("saved tags", saved.json()["tags"] == ["feishu_bot"])

    invalid = c.put(
        f"/api/admin/flows/{flow_id}/parameters",
        json={"defs": [param("9bad", "错误名称")], "tags": []},
    )
    check(
        "reject invalid parameter name",
        invalid.status_code == 400,
        invalid.text[:300],
    )

    form = c.get(
        f"/api/flows/{flow_id}/run-form", params={"executor_id": executor_id}
    )
    check("run form", form.status_code == 200, form.text[:300])
    if form.status_code == 200:
        fields = {item["name"]: item for item in form.json()["fields"]}
        check("form hides hidden fixed param", "source" not in fields)
        check("form has userId", fields.get("userId", {}).get("value") == "1adg6f78")
        check("form userId readonly", fields.get("userId", {}).get("editable") is False)
        check("form input editable", fields.get("material_code", {}).get("editable") is True)
        check(
            "form select options",
            len(fields.get("warehouse", {}).get("options", [])) == 2,
        )

    user_name = f"paramtest{suffix}"
    created_user = c.post(
        "/api/admin/users",
        json={
            "username": user_name,
            "password": "Test@123456",
            "display_name": f"参数测试账号-{suffix}",
            "department_id": department_id,
            "flow_ids": [flow_id],
        },
    )
    check("create department account", created_user.status_code == 200, created_user.text[:300])

    u = httpx.Client(base_url=BASE, trust_env=False, timeout=30)
    u_login = u.post(
        "/api/auth/login", json={"username": user_name, "password": "Test@123456"}
    )
    check("department account login", u_login.status_code == 200, u_login.text[:200])
    if u_login.status_code == 200:
        u.headers["X-CSRF-Token"] = u.cookies.get("rpa_csrf") or ""
        if u_login.json()["user"]["must_change_password"]:
            changed = u.post(
                "/api/auth/change-password",
                json={"old_password": "Test@123456", "new_password": "Test@123457"},
            )
            check(
                "department account change password",
                changed.status_code == 200,
                changed.text[:200],
            )
            u.headers["X-CSRF-Token"] = u.cookies.get("rpa_csrf") or ""

        business_flows = u.get("/api/flows")
        check(
            "department sees assigned flow",
            business_flows.status_code == 200
            and any(item["id"] == flow_id for item in business_flows.json()["flows"]),
            business_flows.text[:200],
        )

        business_executors = u.get("/api/executors").json()["executors"]
        target = next(
            (item for item in business_executors if item["id"] == executor_id), None
        )
        check(
            "department executor exposes user-id flag",
            bool(target and target.get("has_business_user_id")),
            str(business_executors)[:300],
        )

        business_form = u.get(
            f"/api/flows/{flow_id}/run-form", params={"executor_id": executor_id}
        )
        check(
            "department run form resolves user id",
            business_form.status_code == 200
            and any(
                field["name"] == "userId" and field["value"] == "1adg6f78"
                for field in business_form.json().get("fields", [])
            ),
            business_form.text[:300],
        )

        business_run = u.post(
            f"/api/flows/{flow_id}/run",
            json={
                "executor_id": executor_id,
                "client_token": uuid.uuid4().hex,
                "parameters": {"material_code": "M-002"},
            },
        )
        check(
            "department run blocked by undeclared params",
            business_run.status_code == 400
            and _error_code(business_run) == "param_not_declared",
            business_run.text[:300],
        )
        u.post("/api/auth/logout")

    token = uuid.uuid4().hex
    missing = c.post(
        f"/api/flows/{flow_id}/run",
        json={"executor_id": executor_id, "client_token": token, "parameters": {}},
    )
    check(
        "required parameter rejected",
        missing.status_code == 400 and _error_code(missing) == "param_required",
        missing.text[:300],
    )

    not_declared = c.post(
        f"/api/flows/{flow_id}/run",
        json={
            "executor_id": executor_id,
            "client_token": uuid.uuid4().hex,
            "parameters": {"material_code": "M-001", "userId": "hacked"},
        },
    )
    check(
        "undeclared parameters rejected when deployment schema is empty",
        not_declared.status_code == 400 and _error_code(not_declared) == "param_not_declared",
        not_declared.text[:400],
    )
    if not_declared.status_code == 400:
        message = not_declared.json()["detail"]["message"]
        check("not-declared message lists params", "userId" in message, message)

    cleared = c.patch(
        f"/api/admin/executors/{executor_id}", json={"business_user_id": ""}
    )
    check("clear executor user id", cleared.status_code == 200, cleared.text[:200])
    executor_missing = c.post(
        f"/api/flows/{flow_id}/run",
        json={
            "executor_id": executor_id,
            "client_token": uuid.uuid4().hex,
            "parameters": {"material_code": "M-001", "warehouse": "A"},
        },
    )
    check(
        "executor without user id rejected",
        executor_missing.status_code == 400
        and _error_code(executor_missing) == "executor_param_missing",
        executor_missing.text[:300],
    )

    business_executors = c.get("/api/executors").json()["executors"]
    target = next((item for item in business_executors if item["id"] == executor_id), None)
    check(
        "business executor list exposes has_business_user_id only",
        target is not None
        and target.get("has_business_user_id") is False
        and "business_user_id" not in target,
        str(target),
    )

    print()
    if FAILURES:
        print(f"失败 {len(FAILURES)} 项：{', '.join(FAILURES)}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
