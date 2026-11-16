from __future__ import annotations

import time
import uuid

import httpx

BASE = "http://127.0.0.1:8080"


def main() -> int:
    c = httpx.Client(base_url=BASE, trust_env=False, timeout=30)
    r = c.post("/api/auth/login", json={"username": "testdept", "password": "Test@123456"})
    if r.status_code != 200:
        r = c.post("/api/auth/login", json={"username": "testdept", "password": "Test@12345"})
    print("login", r.status_code, r.text[:200])
    if r.status_code != 200:
        return 1
    c.headers["X-CSRF-Token"] = c.cookies.get("rpa_csrf") or ""

    flows = c.get("/api/flows").json()["flows"]
    if not flows:
        print("no flows")
        return 1
    flow = flows[0]
    executors = c.get("/api/executors").json()["executors"]
    if not executors:
        print("no executors")
        return 1
    print("flow", flow["display_name"], flow["deployment_status"], flow["worker_online"])

    run = c.post(
        f"/api/flows/{flow['id']}/run",
        json={"executor_id": executors[0]["id"], "client_token": uuid.uuid4().hex},
    )
    print("run", run.status_code)
    print(run.text[:1000])
    if run.status_code != 200:
        return 1
    record = run.json()["run"]
    prefect_run_id = record["prefect_flow_run_id"]

    # 连续轮询几次状态
    for index in range(4):
        time.sleep(2)
        current = c.get(f"/api/flows/{flow['id']}/current")
        print("current", index, current.status_code, current.text[:800])

    cancel = c.post(
        f"/api/flows/{flow['id']}/cancel",
        json={"prefect_flow_run_id": prefect_run_id},
    )
    print("cancel", cancel.status_code)
    print(cancel.text[:1000])

    for index in range(5):
        time.sleep(2)
        current = c.get(f"/api/flows/{flow['id']}/current")
        print("after cancel", index, current.status_code, current.text[:800])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
